/**
 * TOBI SHORTS STUDIO — API client layer (Phase 5).
 *
 * Wired to the Phase 1–4 FastAPI backend (/api/auth, /api/projects,
 * /api/clips, /api/jobs, /api/settings, /api/youtube).
 * Automatically attaches Bearer tokens and rotates access tokens via /auth/refresh.
 */

import axios, { type AxiosError, type AxiosInstance, type InternalAxiosRequestConfig } from "axios";

const API_BASE = "/api";
const TOKEN_KEY = "tobi_token";
const REFRESH_TOKEN_KEY = "tobi_refresh_token";

export const api: AxiosInstance = axios.create({
  baseURL: API_BASE,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY);
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

let refreshPromise: Promise<string | null> | null = null;

async function attemptTokenRefresh(): Promise<string | null> {
  const refresh = localStorage.getItem(REFRESH_TOKEN_KEY);
  if (!refresh) return null;
  try {
    const { data } = await axios.post<{ access_token: string; refresh_token: string }>(
      `${API_BASE}/auth/refresh`,
      { refresh_token: refresh },
    );
    localStorage.setItem(TOKEN_KEY, data.access_token);
    localStorage.setItem(REFRESH_TOKEN_KEY, data.refresh_token);
    return data.access_token;
  } catch {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
    return null;
  }
}

api.interceptors.response.use(
  (res) => res,
  async (error: AxiosError) => {
    const original = error.config as (InternalAxiosRequestConfig & { _retry?: boolean }) | undefined;
    if (
      error.response?.status === 401 &&
      original &&
      !original._retry &&
      !original.url?.includes("/auth/login") &&
      !original.url?.includes("/auth/refresh")
    ) {
      original._retry = true;
      if (!refreshPromise) {
        refreshPromise = attemptTokenRefresh().finally(() => {
          refreshPromise = null;
        });
      }
      const newToken = await refreshPromise;
      if (newToken) {
        original.headers.Authorization = `Bearer ${newToken}`;
        return api(original);
      }
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem(REFRESH_TOKEN_KEY);
      if (
        typeof window !== "undefined" &&
        !window.location.pathname.startsWith("/login") &&
        !window.location.pathname.startsWith("/register")
      ) {
        window.location.href = "/login";
      }
    }
    return Promise.reject(error);
  },
);

/* ------------------------------------------------------------------ */
/* Types                                                              */
/* ------------------------------------------------------------------ */

export interface User {
  id: number;
  email: string;
  name: string | null;
  is_active?: boolean;
}

export interface Project {
  id: number;
  name: string;
  source_type: "youtube" | "upload";
  source_url: string | null;
  user_id: number;
  status: string;
  clip_mode: "fixed" | "smart";
  duration_seconds: number | null;
  file_size_bytes: number | null;
  clip_count: number;
  latest_job_id: number | null;
  latest_job_status: string | null;
  created_at: string;
  updated_at: string;
}

export interface Clip {
  id: number;
  project_id: number;
  part_number: number;
  start_time: number | null;
  end_time: number | null;
  duration_seconds: number | null;
  score: number;
  reason: string | null;
  file_path: string | null;
  thumbnail_path: string | null;
  title: string | null;
  description: string | null;
  tags: string | null;
  title_options: string[] | null;
  thumbnail_frame_seconds: number | null;
  status: string;
  youtube_video_id: string | null;
  youtube_url: string | null;
  uploaded_at: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface Job {
  id: number;
  project_id: number;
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
  clip_mode: "fixed" | "smart";
  output_width: number;
  output_height: number;
  default_privacy_status: "private" | "unlisted" | "public";
  auto_upload: boolean;
  default_hashtags: string;
  upload_interval_seconds: number;
  max_concurrent_jobs: number;
  caption_font: string;
  caption_font_size: number;
  caption_color: string;
  caption_position: "center" | "bottom" | "top";
  google_client_id: string | null;
  google_client_secret?: string | null;
  google_configured: boolean;
  google_redirect_uris: string[];
}

export interface LoginResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface UploadResult {
  clip_id: number;
  status: "success" | "failed" | "scheduled" | "skipped";
  youtube_video_id?: string | null;
  youtube_url?: string | null;
  error?: string | null;
}

export interface UploadResponse {
  results: UploadResult[];
}

export interface UploadRequest {
  clip_ids: number[];
  privacy_status: "private" | "unlisted" | "public";
  scheduled_at?: string | null;
}

export interface UploadRecordItem {
  id: number;
  clip_id: number;
  status: string;
  youtube_video_id: string | null;
  youtube_url: string | null;
  error_message: string | null;
  scheduled_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DailyQueueConfig {
  enabled: boolean;
  hour: number;
  minute: number;
  privacy_status: "private" | "unlisted" | "public";
  next_run_at: string | null;
  queued_clip_ids: number[];
}

/* ------------------------------------------------------------------ */
/* Helpers                                                            */
/* ------------------------------------------------------------------ */

export function getClipFileUrl(clipId: number): string {
  return `/api/clips/${clipId}/file`;
}

export function getClipThumbnailUrl(clipId: number): string {
  return `/api/clips/${clipId}/thumbnail`;
}

/* ------------------------------------------------------------------ */
/* Auth                                                               */
/* ------------------------------------------------------------------ */

export async function login(email: string, password: string): Promise<LoginResponse> {
  const form = new URLSearchParams();
  form.append("username", email);
  form.append("password", password);

  const { data } = await api.post<LoginResponse>("/auth/login", form, {
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
  });

  localStorage.setItem(TOKEN_KEY, data.access_token);
  if (data.refresh_token) {
    localStorage.setItem(REFRESH_TOKEN_KEY, data.refresh_token);
  }
  return data;
}

export async function register(email: string, password: string, name?: string): Promise<User> {
  const { data } = await api.post<User>("/auth/register", { email, password, name });
  return data;
}

export async function getMe(): Promise<User> {
  const { data } = await api.get<User>("/auth/me");
  return data;
}

export function isAuthenticated(): boolean {
  return !!localStorage.getItem(TOKEN_KEY);
}

export async function logout(): Promise<void> {
  const refresh = localStorage.getItem(REFRESH_TOKEN_KEY);
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
  if (refresh) {
    try {
      await axios.post(`${API_BASE}/auth/logout`, { refresh_token: refresh });
    } catch {
      // Best-effort revocation
    }
  }
}

/* ------------------------------------------------------------------ */
/* Projects                                                           */
/* ------------------------------------------------------------------ */

export async function listProjects(): Promise<Project[]> {
  const { data } = await api.get<Project[]>("/projects");
  return data;
}

export async function getProject(projectId: number): Promise<Project> {
  const { data } = await api.get<Project>(`/projects/${projectId}`);
  return data;
}

export async function createProjectFromUrl(payload: {
  url: string;
  auto_generate?: boolean;
  clip_duration_seconds?: number;
  mode?: "fixed" | "smart";
}): Promise<Project> {
  const form = new FormData();
  form.append("url", payload.url);
  form.append("auto_generate", String(payload.auto_generate ?? true));
  if (payload.clip_duration_seconds != null) {
    form.append("clip_duration_seconds", String(payload.clip_duration_seconds));
  }
  if (payload.mode) {
    form.append("mode", payload.mode);
  }
  const { data } = await api.post<Project>("/projects", form);
  return data;
}

export async function createProjectFromFile(payload: {
  file: File;
  auto_generate?: boolean;
  clip_duration_seconds?: number;
  mode?: "fixed" | "smart";
}): Promise<Project> {
  const form = new FormData();
  form.append("file", payload.file);
  form.append("auto_generate", String(payload.auto_generate ?? true));
  if (payload.clip_duration_seconds != null) {
    form.append("clip_duration_seconds", String(payload.clip_duration_seconds));
  }
  if (payload.mode) {
    form.append("mode", payload.mode);
  }
  const { data } = await api.post<Project>("/projects", form);
  return data;
}

export async function processProject(
  projectId: number,
  payload?: { clip_duration_seconds?: number; mode?: "fixed" | "smart" },
): Promise<{ message: string; job_id: number; project_id: number }> {
  const { data } = await api.post<{ message: string; job_id: number; project_id: number }>(
    `/projects/${projectId}/process`,
    payload ?? {},
  );
  return data;
}

export async function listProjectClips(projectId: number): Promise<Clip[]> {
  const { data } = await api.get<Clip[]>(`/projects/${projectId}/clips`);
  return data;
}

export async function deleteProject(projectId: number): Promise<void> {
  await api.delete(`/projects/${projectId}`);
}

/* ------------------------------------------------------------------ */
/* Clips                                                              */
/* ------------------------------------------------------------------ */

export async function listClips(projectId?: number | null): Promise<Clip[]> {
  const params = projectId == null ? undefined : { project_id: projectId };
  const { data } = await api.get<Clip[]>("/clips", { params });
  return data;
}

export async function getClip(clipId: number): Promise<Clip> {
  const { data } = await api.get<Clip>(`/clips/${clipId}`);
  return data;
}

export async function updateClip(
  clipId: number,
  payload: {
    title?: string;
    description?: string;
    tags?: string;
    start_time?: number;
    end_time?: number;
    thumbnail_frame_seconds?: number;
  },
): Promise<Clip> {
  const { data } = await api.patch<Clip>(`/clips/${clipId}`, payload);
  return data;
}

export async function regenerateClipMetadata(
  clipId: number,
  fields: Array<"titles" | "description" | "tags" | "thumbnail_frame"> = [
    "titles",
    "description",
    "tags",
    "thumbnail_frame",
  ],
): Promise<Clip> {
  const { data } = await api.post<Clip>(`/clips/${clipId}/regenerate`, { fields });
  return data;
}

export async function deleteClip(clipId: number): Promise<void> {
  await api.delete(`/clips/${clipId}`);
}

export async function downloadClip(clipId: number): Promise<Blob> {
  const { data } = await api.get<Blob>(`/clips/${clipId}/download`, {
    responseType: "blob",
  });
  return data;
}

export async function downloadClipsZip(clipIds: number[]): Promise<Blob> {
  const { data } = await api.post<Blob>(
    "/clips/download-zip",
    { clip_ids: clipIds },
    { responseType: "blob" },
  );
  return data;
}

/* ------------------------------------------------------------------ */
/* Jobs                                                               */
/* ------------------------------------------------------------------ */

export async function listJobs(): Promise<Job[]> {
  const { data } = await api.get<Job[]>("/jobs");
  return data;
}

export async function getJob(jobId: number): Promise<Job> {
  const { data } = await api.get<Job>(`/jobs/${jobId}`);
  return data;
}

/* ------------------------------------------------------------------ */
/* Settings                                                           */
/* ------------------------------------------------------------------ */

export async function getSettings(): Promise<Settings> {
  const { data } = await api.get<Settings>("/settings");
  return data;
}

export async function updateSettings(payload: Partial<Settings>): Promise<Settings> {
  const { data } = await api.put<Settings>("/settings", payload);
  return data;
}

/* ------------------------------------------------------------------ */
/* YouTube & Scheduling                                               */
/* ------------------------------------------------------------------ */

export async function getChannel(): Promise<Channel> {
  const { data } = await api.get<Channel>("/youtube/channel");
  return data;
}

export async function getYouTubeAuthUrl(): Promise<{ auth_url: string }> {
  const { data } = await api.get<{ auth_url: string }>("/youtube/connect");
  return data;
}

export async function disconnectYouTube(): Promise<{ disconnected: boolean }> {
  const { data } = await api.post<{ disconnected: boolean }>("/youtube/disconnect");
  return data;
}

export async function uploadClips(payload: UploadRequest): Promise<UploadResponse> {
  const { data } = await api.post<UploadResponse>("/youtube/upload", payload);
  return data;
}

export async function retryFailedUploads(): Promise<UploadResponse> {
  const { data } = await api.post<UploadResponse>("/youtube/upload/retry");
  return data;
}

export async function listUploads(params?: {
  clip_id?: number;
  status?: string;
}): Promise<UploadRecordItem[]> {
  const { data } = await api.get<UploadRecordItem[]>("/youtube/uploads", { params });
  return data;
}

export async function cancelScheduledUpload(recordId: number): Promise<void> {
  await api.delete(`/youtube/uploads/${recordId}`);
}

export async function getDailyQueue(): Promise<DailyQueueConfig> {
  const { data } = await api.get<DailyQueueConfig>("/youtube/daily-queue");
  return data;
}

export async function setDailyQueue(payload: {
  enabled: boolean;
  hour: number;
  minute: number;
  privacy_status: "private" | "unlisted" | "public";
}): Promise<DailyQueueConfig> {
  const { data } = await api.post<DailyQueueConfig>("/youtube/daily-queue", payload);
  return data;
}
