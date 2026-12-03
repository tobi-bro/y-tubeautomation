"""YouTube OAuth 2.0 + Data API v3 upload service (Phase 4).

Handles:
- Building the Google OAuth authorization URL
- Exchanging authorization codes for access/refresh tokens
- Refreshing expired access tokens (auto-refresh)
- Resumable video uploads to YouTube with retry
- Quota error detection and graceful handling
- Scheduled uploads via publishAt

OAuth tokens are encrypted at rest using Fernet symmetric encryption keyed
from the application SECRET_KEY. Google passwords are never stored.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from app.core.config import get_youtube_scopes_list, settings


class YouTubeError(RuntimeError):
    pass


class QuotaExceededError(YouTubeError):
    """YouTube API daily quota exhausted."""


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
        scopes: Optional[list[str]] = None,
    ) -> None:
        self.client_id = (client_id or settings.google_client_id or "").strip()
        self.client_secret = (client_secret or settings.google_client_secret or "").strip()
        self.redirect_uri = (redirect_uri or settings.google_redirect_uri or "").strip()
        self.scopes = scopes or get_youtube_scopes_list()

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
        """Auto-refresh expired access tokens using the stored refresh token."""
        if not creds.valid:
            if creds.expired and creds.refresh_token:
                try:
                    creds.refresh(GoogleRequest())
                except RefreshError as exc:
                    raise NotAuthenticatedError(
                        "YouTube refresh token expired or revoked. Re-connect your channel."
                    ) from exc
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
        """Return the authenticated user's channel info (includes subscriber count)."""
        youtube = self._build_client(creds)
        request = youtube.channels().list(part="snippet,statistics", mine=True)
        response = request.execute()
        items = response.get("items", [])
        if not items:
            raise YouTubeError("No YouTube channel found for the authorized account.")
        item = items[0]
        snippet = item.get("snippet", {})
        statistics = item.get("statistics", {})
        return {
            "channel_id": item.get("id"),
            "channel_title": snippet.get("title"),
            "channel_thumbnail": snippet.get("thumbnails", {})
            .get("medium", {})
            .get("url"),
            "subscriber_count": statistics.get("subscriberCount"),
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

        Supports scheduled publishing via ``scheduled_at`` (publishAt).
        Retries on retriable quota/network errors; raises QuotaExceededError
        when the daily quota is exhausted.
        """
        if not os.path.exists(file_path):
            raise YouTubeError(f"Video file not found: {file_path}")

        creds = self.refresh_if_needed(creds)
        youtube = self._build_client(creds)

        full_title = self._finalize_title(title, hashtags)

        body: Dict[str, Any] = {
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
            body["status"]["publishAt"] = (
                scheduled_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            )
            body["status"]["privacyStatus"] = "private"

        media = MediaFileUpload(
            file_path,
            chunksize=1024 * 1024 * 5,  # 5 MB chunks
            resumable=True,
            mimetype="video/mp4",
        )

        try:
            request = youtube.videos().insert(
                part="snippet,status",
                body=body,
                media_body=media,
            )
            response = self._resumable_upload(request)
        finally:
            if media.has_stream() and media.stream() is not None:
                try:
                    media.stream().close()
                except Exception:
                    pass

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
        hashtag_str = hashtags.strip()
        if hashtag_str and "#shorts" not in title.lower():
            title = f"{title} {hashtag_str}".strip()
        return title[:100]

    @staticmethod
    def _parse_tags(hashtags: str) -> list[str]:
        tags = [t.strip() for t in hashtags.replace(",", " ").split() if t.strip()]
        return tags[:15]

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
                reason = exc._get_reason()
                status_code = exc.resp.status
                # Quota exceeded is non-retriable (daily limit).
                if status_code == 403 and ("quotaExceeded" in str(exc) or "quota" in reason.lower()):
                    raise QuotaExceededError(
                        "YouTube API daily quota exceeded (10,000 units/day). "
                        "A Short upload costs ~1,600 units. Quota resets at midnight "
                        "Pacific Time."
                    )
                if status_code in retriable_statuses and retry < max_retries:
                    retry += 1
                    self._sleep_with_backoff(retry)
                    continue
                if status_code == 401:
                    raise NotAuthenticatedError(
                        "YouTube authorization expired or revoked. "
                        "Please reconnect your YouTube channel in Settings."
                    )
                raise YouTubeError(f"YouTube API error (HTTP {status_code}): {reason}")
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
