/**
 * TOBI SHORTS STUDIO — API client layer.
 *
 * Single source of truth for all frontend <-> FastAPI calls.
 * Base URL is "/api", which Vite proxies to http://localhost:8000 in development
 * (see frontend/vite.config.ts). The auth bearer token is read from localStorage
 * and attached to every request automatically.
 */

import axios, { type AxiosInstance } from "axios";

const API_BASE = "/api";
const TOKEN_KEY = "tobi_token";

const api: AxiosInstance = axios.create({
  baseURL: API_BASE,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY);
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

/* ------------------------------------------------------------------ */
/* Types                                                              */
/* ------------------------------------------------------------------ */

export interface User {
  id: number;
  email: string;
  name: string | null;
}

export interface Video {
  id: number;
  title: string;
  source_type: "youtube" | "upload";
  source_url: string | null;
  duration_seconds: number | null;
  file_size_bytes: number | null;
  status: string;
  created_at: string;
  shorts_count: number;
  latest_job_id: number | null;
  latest_job_status: string | null;
}

export interface Short {
  id: number;
  source_video_id: number;
  part_number: number;
  start_time: number | null;
  end_time: number | null;
  duration_seconds: number | null;
  file_path: string | null;
  thumbnail_path: string | null;
  file_url: string | null;
  thumbnail_url: string | null;
  title: string | null;
  description: string | null;
  hashtags: string | null;
  status: string;
  youtube_video_id: string | null;
  youtube_url: string | null;
  uploaded_at: string | null;
  error_message: string | null;
  created_at: string;
}

export interface Job {
  id: number;
  source_video_id: number;
  status: string;
  progress: number;
  total_clips: number;
  completed_clips: number;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface Channel {
  connected: boolean;
  channel_id: string | null;
  channel_title: string | null;
  channel_thumbnail: string | null;
  subscriber_count: string | null;
}

export interface Settings {
  default_clip_duration_seconds: number;
  output_width: number;
  output_height: number;
  default_privacy_status: string;
  auto_upload: boolean;
  default_hashtags: string;
  upload_interval_seconds: number;
  max_concurrent_jobs: number;
  google_client_id: string | null;
  google_client_secret: string | null;
  google_configured: boolean;
  google_redirect_uris: string[];
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface UploadResult {
  short_id: number;
  status: "success" | "failed";
  youtube_video_id?: string;
  youtube_url?: string;
  error?: string;
}

export interface UploadShortsResponse {
  results: UploadResult[];
}

export interface UploadShortsRequest {
  short_ids: number[];
  privacy_status: string;
}

/* ------------------------------------------------------------------ */
/* Auth                                                               */
/* ------------------------------------------------------------------ */

/**
 * Log in with URL-encoded form data (username/password), as required by the
 * FastAPI OAuth2PasswordRequestForm backend endpoint. Preserves the existing
 * URLSearchParams + application/x-www-form-urlencoded fix.
 */
export async function login(email: string, password: string): Promise<LoginResponse> {
  const form = new URLSearchParams();
  form.append("username", email);
  form.append("password", password);

  const { data } = await api.post<LoginResponse>("/auth/login", form, {
    headers: {
      "Content-Type": "application/x-www-form-urlencoded",
    },
  });

  localStorage.setItem(TOKEN_KEY, data.access_token);
  return data;
}

/**
 * Register a new account. Sends JSON { email, password, name? } to /api/auth/register.
 */
export async function register(
  email: string,
  password: string,
  name?: string,
): Promise<User> {
  const { data } = await api.post<User>("/auth/register", {
    email,
    password,
    name,
  });
  return data;
}

/**
 * Fetch the currently authenticated user (GET /api/auth/me). Requires a valid token.
 */
export async function getMe(): Promise<User> {
  const { data } = await api.get<User>("/auth/me");
  return data;
}

/**
 * Alias for getMe(). Kept for callers that prefer the "getCurrentUser" naming.
 */
export async function getCurrentUser(): Promise<User> {
  return getMe();
}

/**
 * Synchronously reports whether a bearer token is present in localStorage.
 */
export function isAuthenticated(): boolean {
  return !!localStorage.getItem(TOKEN_KEY);
}

/**
 * Log out by clearing the stored bearer token. (No backend logout endpoint exists;
 * clearing the client token is sufficient to end the session.)
 */
export function logout(): void {
  localStorage.removeItem(TOKEN_KEY);
}

/* ------------------------------------------------------------------ */
/* Videos                                                             */
/* ------------------------------------------------------------------ */

/** List the current user's source videos. */
export async function listVideos(): Promise<Video[]> {
  const { data } = await api.get<Video[]>("/videos");
  return data;
}

/**
 * Import a YouTube video by URL.
 * POST /api/videos/import/youtube  { url, auto_generate, clip_duration_seconds }
 */
export async function importYouTube(
  url: string,
  autoGenerate: boolean,
  clipDuration: number,
): Promise<Video> {
  const { data } = await api.post<Video>("/videos/import/youtube", {
    url,
    auto_generate: autoGenerate,
    clip_duration_seconds: clipDuration,
  });
  return data;
}

/**
 * Upload a video file as multipart/form-data.
 * POST /api/videos/import/upload  { file, auto_generate, clip_duration_seconds }
 */
export async function importUpload(
  file: File,
  autoGenerate: boolean,
  clipDuration: number,
): Promise<Video> {
  const form = new FormData();
  form.append("file", file);
  form.append("auto_generate", String(autoGenerate));
  form.append("clip_duration_seconds", String(clipDuration));

  const { data } = await api.post<Video>("/videos/import/upload", form);
  return data;
}

/**
 * Queue Shorts generation for a source video.
 * POST /api/videos/{video_id}/generate  { clip_duration_seconds }
 */
export async function generateShorts(
  videoId: number,
  clipDuration: number,
): Promise<{ job_id: number; video_id: number }> {
  const { data } = await api.post<{ job_id: number; video_id: number }>(
    `/videos/${videoId}/generate`,
    { clip_duration_seconds: clipDuration },
  );
  return data;
}

/** Delete a source video and its Shorts. DELETE /api/videos/{video_id} */
export async function deleteVideo(videoId: number): Promise<void> {
  await api.delete(`/videos/${videoId}`);
}

/* ------------------------------------------------------------------ */
/* Shorts                                                             */
/* ------------------------------------------------------------------ */

/**
 * List Shorts, optionally filtered by source video.
 * GET /api/shorts  ?source_video_id=...
 */
export async function listShorts(sourceVideoId?: number | null): Promise<Short[]> {
  const params = sourceVideoId == null ? undefined : { source_video_id: sourceVideoId };
  const { data } = await api.get<Short[]>("/shorts", { params });
  return data;
}

/**
 * Update a Short's title/description/hashtags.
 * PUT /api/shorts/{short_id}  { title?, description?, hashtags? }
 */
export async function updateShort(
  shortId: number,
  payload: { title?: string; description?: string; hashtags?: string },
): Promise<Short> {
  const { data } = await api.put<Short>(`/shorts/${shortId}`, payload);
  return data;
}

/** Delete a Short. DELETE /api/shorts/{short_id} */
export async function deleteShort(shortId: number): Promise<void> {
  await api.delete(`/shorts/${shortId}`);
}

/* ------------------------------------------------------------------ */
/* Downloads                                                          */
/* ------------------------------------------------------------------ */

/**
 * Download a single Short MP4 (authenticated).
 * GET /api/shorts/{short_id}/download  (Bearer token, responseType: blob)
 */
export async function downloadShort(shortId: number): Promise<Blob> {
  const { data } = await api.get<Blob>(`/shorts/${shortId}/download`, {
    responseType: "blob",
  });
  return data;
}

/**
 * Download all completed Shorts for a source video as a ZIP (authenticated).
 * GET /api/shorts/download-all?source_video_id={id}  (Bearer token, responseType: blob)
 */
export async function downloadAllShorts(sourceVideoId: number): Promise<Blob> {
  const { data } = await api.get<Blob>("/shorts/download-all", {
    params: { source_video_id: sourceVideoId },
    responseType: "blob",
  });
  return data;
}

/* ------------------------------------------------------------------ */
/* Jobs                                                               */
/* ------------------------------------------------------------------ */

/** List the current user's processing jobs. */
export async function listJobs(): Promise<Job[]> {
  const { data } = await api.get<Job[]>("/jobs");
  return data;
}

/* ------------------------------------------------------------------ */
/* Settings                                                           */
/* ------------------------------------------------------------------ */

/** Get the current user's settings. GET /api/settings */
export async function getSettings(): Promise<Settings> {
  const { data } = await api.get<Settings>("/settings");
  return data;
}

/** Update the current user's settings. PUT /api/settings */
export async function updateSettings(payload: Partial<Settings>): Promise<Settings> {
  const { data } = await api.put<Settings>("/settings", payload);
  return data;
}

/* ------------------------------------------------------------------ */
/* YouTube / Upload                                                   */
/* ------------------------------------------------------------------ */

/** Get the connected YouTube channel. GET /api/upload/youtube/channel */
export async function getChannel(): Promise<Channel> {
  const { data } = await api.get<Channel>("/upload/youtube/channel");
  return data;
}

/** Start YouTube OAuth and get the authorization URL. GET /api/upload/youtube/connect */
export async function getYouTubeAuthUrl(): Promise<{ auth_url: string }> {
  const { data } = await api.get<{ auth_url: string }>("/upload/youtube/connect");
  return data;
}

/** Disconnect the connected YouTube channel. POST /api/upload/youtube/disconnect */
export async function disconnectYouTube(): Promise<{ disconnected: boolean }> {
  const { data } = await api.post<{ disconnected: boolean }>("/upload/youtube/disconnect");
  return data;
}

/**
 * Upload Shorts to YouTube.
 * POST /api/upload/shorts  { short_ids, privacy_status }
 */
export async function uploadShorts(
  payload: UploadShortsRequest,
): Promise<UploadShortsResponse> {
  const { data } = await api.post<UploadShortsResponse>("/upload/shorts", payload);
  return data;
}
