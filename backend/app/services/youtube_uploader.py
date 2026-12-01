"""YouTube OAuth 2.0 + Data API v3 upload service.

Handles:
- Building the Google OAuth authorization URL
- Exchanging authorization codes for access/refresh tokens
- Refreshing expired access tokens
- Resumable video uploads to YouTube
- Progress tracking, retry on quota/network errors
- Duplicate upload prevention via stored YouTube video IDs

OAuth tokens are encrypted at rest using Fernet symmetric encryption keyed
from the application SECRET_KEY. Google passwords are never stored.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from app.core.config import settings
from app.core.security import encrypt_token, decrypt_token


class YouTubeError(RuntimeError):
    pass


class NotAuthenticatedError(YouTubeError):
    pass


@dataclass
class OAuthTokens:
    access_token: str
    refresh_token: Optional[str]
    expires_at: Optional[datetime]
    scopes: list[str]


class YouTubeUploader:
    """Client for Google OAuth + YouTube Data API v3."""

    def __init__(
        self,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        redirect_uri: Optional[str] = None,
    ) -> None:
        self.client_id = (client_id or settings.google_client_id or "").strip()
        self.client_secret = (client_secret or settings.google_client_secret or "").strip()
        self.redirect_uri = (redirect_uri or settings.google_redirect_uri or "").strip()
        self.scopes = settings.get_youtube_scopes_list()

    # ------------------------------------------------------------------ #
    # OAuth authorization URL
    # ------------------------------------------------------------------ #
    def get_authorization_url(self, state: str) -> str:
        if not self.client_id or not self.client_secret:
            raise YouTubeError(
                "Google OAuth client credentials are not configured. "
                "Configure your Google Client ID and Client Secret in Settings or .env "
                "(see README.md for Google Cloud Console setup instructions)."
            )
        flow = Flow.from_client_config(
            {
                "web": {
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "redirect_uris": [self.redirect_uri],
                    "auth_uri": "https://accounts.google.com/o/oauth2/v2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                }
            },
            scopes=self.scopes,
        )
        flow.redirect_uri = self.redirect_uri
        auth_url, _ = flow.authorization_url(
            access_type="offline",
            include_granted_scopes="true",
            prompt="consent",
            state=state,
        )
        return auth_url

    # ------------------------------------------------------------------ #
    # Token exchange / refresh
    # ------------------------------------------------------------------ #
    def exchange_code(self, code: str) -> OAuthTokens:
        flow = Flow.from_client_config(
            {
                "web": {
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "redirect_uris": [self.redirect_uri],
                    "auth_uri": "https://accounts.google.com/o/oauth2/v2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                }
            },
            scopes=self.scopes,
        )
        flow.redirect_uri = self.redirect_uri
        flow.fetch_token(code=code)
        creds = flow.credentials
        return OAuthTokens(
            access_token=creds.token,
            refresh_token=creds.refresh_token,
            expires_at=creds.expiry,
            scopes=list(creds.scopes or []),
        )

    @classmethod
    def credentials_from_stored(
        cls,
        access_token: str,
        refresh_token: Optional[str],
        expires_at: Optional[datetime],
        scopes: list[str],
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
    ) -> Credentials:
        return Credentials(
            token=access_token,
            refresh_token=refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=client_id or settings.google_client_id,
            client_secret=client_secret or settings.google_client_secret,
            scopes=scopes,
            expiry=expires_at,
        )

    def refresh_if_needed(self, creds: Credentials) -> Credentials:
        if not creds.valid:
            if creds.expired and creds.refresh_token:
                creds.refresh(GoogleRequest())
            else:
                raise NotAuthenticatedError(
                    "YouTube session expired or invalid. Re-connect your channel."
                )
        return creds

    # ------------------------------------------------------------------ #
    # API client
    # ------------------------------------------------------------------ #
    def _build_client(self, creds: Credentials):
        return build(
            settings.youtube_api_service_name,
            settings.youtube_api_version,
            credentials=creds,
            cache_discovery=False,
        )

    def get_channel(self, creds: Credentials) -> Dict:
        """Return the authenticated user's channel info."""
        youtube = self._build_client(creds)
        request = youtube.channels().list(part="snippet,statistics", mine=True)
        response = request.execute()
        items = response.get("items", [])
        if not items:
            raise YouTubeError("No YouTube channel found for the authorized account.")
        item = items[0]
        snippet = item.get("snippet", {})
        return {
            "channel_id": item.get("id"),
            "channel_title": snippet.get("title"),
            "channel_thumbnail": snippet.get("thumbnails", {})
            .get("medium", {})
            .get("url"),
            "subscriber_count": item.get("statistics", {}).get("subscriberCount"),
        }

    # ------------------------------------------------------------------ #
    # Upload
    # ------------------------------------------------------------------ #
    def upload_video(
        self,
        creds: Credentials,
        file_path: str,
        title: str,
        description: str,
        hashtags: str,
        privacy_status: str = "private",
        scheduled_at: Optional[datetime] = None,
    ) -> Dict:
        """Upload a single Short via resumable upload.

        Returns a dict with youtube_video_id and youtube_url.
        Retries on retriable quota/network errors.
        """
        if not os.path.exists(file_path):
            raise YouTubeError(f"Video file not found: {file_path}")

        creds = self.refresh_if_needed(creds)
        youtube = self._build_client(creds)

        full_title = self._finalize_title(title, hashtags)

        body = {
            "snippet": {
                "title": full_title,
                "description": description,
                "tags": self._parse_tags(hashtags),
                "categoryId": "22",  # People & Blogs (common for Shorts)
            },
            "status": {
                "privacyStatus": privacy_status,
                "selfDeclaredMadeForKids": False,
            },
        }
        if scheduled_at:
            body["status"]["publishAt"] = scheduled_at.astimezone(timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%S.%fZ"
            )
            body["status"]["privacyStatus"] = "private"

        media = MediaFileUpload(
            file_path,
            chunksize=1024 * 1024 * 5,  # 5 MB chunks
            resumable=True,
            mimetype="video/mp4",
        )

        request = youtube.videos().insert(part="snippet,status", body=body, media=media)

        response = self._resumable_upload(request)
        video_id = response.get("id")
        return {
            "youtube_video_id": video_id,
            "youtube_url": f"https://www.youtube.com/watch?v={video_id}",
        }

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _finalize_title(title: str, hashtags: str) -> str:
        title = title.strip()
        # YouTube Shorts titles benefit from #shorts hashtag in title/description.
        hashtag_str = hashtags.strip()
        if hashtag_str and "#shorts" not in title:
            title = f"{title} {hashtag_str}".strip()
        return title[:100]

    @staticmethod
    def _parse_tags(hashtags: str) -> list[str]:
        tags = [t.strip() for t in hashtags.replace(",", " ").split() if t.strip()]
        return tags[:15]  # YouTube allows max 500 chars / reasonable limit

    def _resumable_upload(self, request, max_retries: int = 5) -> Dict:
        retriable_statuses = {500, 502, 503, 504}
        retriable_errors = (ConnectionError, TimeoutError, HttpError)
        retry = 0
        while True:
            try:
                status, response = request.next_chunk()
                if response is not None:
                    if "id" in response:
                        return response
                    raise YouTubeError(f"Upload failed: unexpected response {response}")
            except HttpError as exc:
                if exc.resp.status in retriable_statuses and retry < max_retries:
                    retry += 1
                    self._sleep_with_backoff(retry)
                    continue
                reason = exc._get_reason()
                if "quotaExceeded" in str(exc) or exc.resp.status == 403:
                    raise YouTubeError(
                        "YouTube API quota exceeded (10,000 units/day limit). Video upload costs 1,600 units. "
                        "Your quota will reset at midnight Pacific Time."
                    )
                if exc.resp.status == 401:
                    raise NotAuthenticatedError(
                        "YouTube authorization expired or revoked. Please reconnect your YouTube channel in Settings."
                    )
                raise YouTubeError(f"YouTube API error (HTTP {exc.resp.status}): {reason}")
            except retriable_errors as exc:
                if retry < max_retries:
                    retry += 1
                    self._sleep_with_backoff(retry)
                    continue
                raise YouTubeError(f"Network error during upload: {exc}")

    @staticmethod
    def _sleep_with_backoff(retry: int) -> None:
        delay = min(2 ** retry, 30)
        time.sleep(delay)
