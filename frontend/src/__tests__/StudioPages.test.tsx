import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ClipEditorPage } from "@/pages/ClipEditorPage";
import { ProjectDetailPage } from "@/pages/ProjectDetailPage";
import { ScheduleCalendarPage } from "@/pages/ScheduleCalendarPage";
import { ToastProvider } from "@/hooks/useToast";
import * as api from "@/lib/api";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    getProject: vi.fn(),
    listProjectClips: vi.fn(),
    getJob: vi.fn(),
    getClip: vi.fn(),
    updateClip: vi.fn(),
    regenerateClipMetadata: vi.fn(),
    getChannel: vi.fn(),
    getSettings: vi.fn(),
    getDailyQueue: vi.fn(),
    setDailyQueue: vi.fn(),
    listUploads: vi.fn(),
    listClips: vi.fn(),
  };
});

function wrap(ui: React.ReactNode, initialEntries: string[]) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <MemoryRouter initialEntries={initialEntries}>{ui}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

const sampleClip: api.Clip = {
  id: 10,
  project_id: 1,
  part_number: 1,
  start_time: 5,
  end_time: 45,
  duration_seconds: 40,
  score: 92,
  reason: "Strong opening hook",
  file_path: "storage/clips/p1.mp4",
  thumbnail_path: "storage/clips/p1.jpg",
  title: "Insane Clutch Play",
  description: "Unbelievable clutch moment #shorts",
  tags: "#shorts #gaming clutch",
  title_options: ["Insane Clutch Play", "How Did This Happen?!", "Best Moment Ever"],
  thumbnail_frame_seconds: 12,
  status: "generated",
  youtube_video_id: null,
  youtube_url: null,
  uploaded_at: null,
  error_message: null,
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};

describe("Phase 5 Studio Pages", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getChannel).mockResolvedValue({
      connected: true,
      channel_id: "UC123",
      channel_title: "Tobi Channel",
      channel_thumbnail: null,
      subscriber_count: "5000",
    });
    vi.mocked(api.getSettings).mockResolvedValue({
      default_clip_duration_seconds: 90,
      clip_mode: "smart",
      output_width: 1080,
      output_height: 1920,
      default_privacy_status: "private",
      auto_upload: false,
      default_hashtags: "#shorts",
      upload_interval_seconds: 60,
      max_concurrent_jobs: 2,
      caption_font: "Arial",
      caption_font_size: 48,
      caption_color: "white",
      caption_position: "center",
      google_client_id: null,
      google_configured: true,
      google_redirect_uris: [],
    });
  });

  it("renders ProjectDetailPage with live job progress and multi-select toolbar", async () => {
    vi.mocked(api.getProject).mockResolvedValue({
      id: 1,
      name: "Epic Stream VOD",
      source_type: "youtube",
      source_url: "https://youtube.com/watch?v=abc",
      user_id: 1,
      status: "processing",
      clip_mode: "smart",
      duration_seconds: 600,
      file_size_bytes: 50000000,
      clip_count: 1,
      latest_job_id: 7,
      latest_job_status: "running",
      created_at: "2026-12-01T10:00:00Z",
      updated_at: "2026-12-01T10:00:00Z",
    });
    vi.mocked(api.getJob).mockResolvedValue({
      id: 7,
      project_id: 1,
      status: "running",
      progress: 65,
      total_clips: 4,
      completed_clips: 2,
      error_message: null,
      created_at: "2026-12-01T10:00:00Z",
      updated_at: "2026-12-01T10:00:00Z",
    });
    vi.mocked(api.listProjectClips).mockResolvedValue([sampleClip]);

    wrap(
      <Routes>
        <Route path="/projects/:id" element={<ProjectDetailPage />} />
      </Routes>,
      ["/projects/1"],
    );

    await waitFor(() => {
      expect(screen.getByText("Epic Stream VOD")).toBeInTheDocument();
      expect(screen.getByText("65%")).toBeInTheDocument();
      expect(screen.getByText("Insane Clutch Play")).toBeInTheDocument();
    });

    // Multi-select reveals ZIP, Schedule, and Upload Now actions
    fireEvent.click(screen.getByLabelText("Select Part 1"));
    expect(screen.getByText("Download ZIP")).toBeInTheDocument();
    expect(screen.getByText("Schedule Selected")).toBeInTheDocument();
    expect(screen.getByText("Upload Now")).toBeInTheDocument();
  });

  it("renders ClipEditorPage with AI title options and saves changes", async () => {
    vi.mocked(api.getClip).mockResolvedValue(sampleClip);
    vi.mocked(api.updateClip).mockResolvedValue({ ...sampleClip, title: "How Did This Happen?!" });

    wrap(
      <Routes>
        <Route path="/clips/:id" element={<ClipEditorPage />} />
      </Routes>,
      ["/clips/10"],
    );

    await waitFor(() => {
      expect(screen.getByText("Clip Editor — Part 1")).toBeInTheDocument();
      expect(screen.getByText("How Did This Happen?!")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("How Did This Happen?!"));
    fireEvent.click(screen.getByRole("button", { name: /save changes/i }));

    await waitFor(() => {
      expect(api.updateClip).toHaveBeenCalledWith(
        10,
        expect.objectContaining({ title: "How Did This Happen?!" }),
      );
    });
  });

  it("renders ScheduleCalendarPage with daily 6 PM queue and upload records", async () => {
    vi.mocked(api.getDailyQueue).mockResolvedValue({
      enabled: true,
      hour: 18,
      minute: 0,
      privacy_status: "public",
      next_run_at: "2026-12-02T18:00:00Z",
      queued_clip_ids: [10],
    });
    vi.mocked(api.listUploads).mockResolvedValue([
      {
        id: 1,
        clip_id: 10,
        status: "scheduled",
        youtube_video_id: null,
        youtube_url: null,
        error_message: null,
        scheduled_at: "2026-12-02T18:00:00Z",
        created_at: "2026-12-01T10:00:00Z",
        updated_at: "2026-12-01T10:00:00Z",
      },
    ]);
    vi.mocked(api.listClips).mockResolvedValue([sampleClip]);

    wrap(
      <Routes>
        <Route path="/schedule" element={<ScheduleCalendarPage />} />
      </Routes>,
      ["/schedule"],
    );

    await waitFor(() => {
      expect(screen.getByText("Daily Auto-Post Queue")).toBeInTheDocument();
      expect(screen.getByText("Insane Clutch Play")).toBeInTheDocument();
    });
  });
});
