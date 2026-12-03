import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  Sparkles,
  Download,
  Upload,
  Calendar,
  CheckSquare,
  Square,
  AlertCircle,
  RefreshCw,
  Wand2,
} from "lucide-react";
import {
  ShortCard,
  ProgressIndicator,
  SkeletonClipGrid,
  VideoPreviewModal,
  ScheduleModal,
} from "@/components";
import {
  getProject,
  listProjectClips,
  getJob,
  processProject,
  downloadClipsZip,
  uploadClips,
  getChannel,
  getSettings,
  type Clip,
} from "@/lib/api";
import { errorToString } from "@/lib/error";
import { formatDuration, formatFileSize } from "@/lib/utils";
import { useToast } from "@/hooks/useToast";

export function ProjectDetailPage() {
  const { id } = useParams<{ id: string }>();
  const projectId = Number(id);
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [previewClip, setPreviewClip] = useState<Clip | null>(null);
  const [scheduleClips, setScheduleClips] = useState<Clip[]>([]);
  const [mode, setMode] = useState<"smart" | "fixed">("smart");
  const [downloadingZip, setDownloadingZip] = useState(false);

  const projectQuery = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => getProject(projectId),
    enabled: Number.isFinite(projectId),
    refetchInterval: (query) => {
      const p = query.state.data;
      return p?.latest_job_status === "pending" || p?.latest_job_status === "running" ? 2000 : false;
    },
  });

  const project = projectQuery.data;
  const jobId = project?.latest_job_id ?? null;

  const jobQuery = useQuery({
    queryKey: ["job", jobId],
    queryFn: () => getJob(jobId!),
    enabled: jobId != null,
    refetchInterval: (query) => {
      const j = query.state.data;
      return j?.status === "pending" || j?.status === "running" ? 2000 : false;
    },
  });

  const job = jobQuery.data ?? null;
  const isJobActive = job?.status === "pending" || job?.status === "running";

  const clipsQuery = useQuery({
    queryKey: ["project-clips", projectId],
    queryFn: () => listProjectClips(projectId),
    enabled: Number.isFinite(projectId),
    refetchInterval: isJobActive ? 2500 : false,
  });

  const channelQuery = useQuery({
    queryKey: ["youtube-channel"],
    queryFn: getChannel,
  });

  const settingsQuery = useQuery({
    queryKey: ["settings"],
    queryFn: getSettings,
  });

  const processMutation = useMutation({
    mutationFn: () =>
      processProject(projectId, {
        mode,
        clip_duration_seconds: settingsQuery.data?.default_clip_duration_seconds || 90,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["project", projectId] });
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      toast({ title: "Processing job queued!", type: "success" });
    },
    onError: (err) => {
      toast({ title: "Failed to queue job", description: errorToString(err), type: "error" });
    },
  });

  const uploadMutation = useMutation({
    mutationFn: (payload: { clipIds: number[]; scheduledAt?: string; privacy?: "private" | "unlisted" | "public" }) =>
      uploadClips({
        clip_ids: payload.clipIds,
        privacy_status: payload.privacy || settingsQuery.data?.default_privacy_status || "private",
        scheduled_at: payload.scheduledAt ?? null,
      }),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ["project-clips", projectId] });
      queryClient.invalidateQueries({ queryKey: ["uploads"] });
      setScheduleClips([]);
      setSelectedIds(new Set());
      const ok = data.results.filter((r) => r.status === "success" || r.status === "scheduled").length;
      const fail = data.results.filter((r) => r.status === "failed").length;
      if (ok > 0) {
        toast({ title: `${ok} clip(s) processed`, description: fail > 0 ? `${fail} failed` : undefined, type: "success" });
      } else if (fail > 0) {
        toast({ title: "Upload failed", description: data.results[0]?.error || "Check error", type: "error" });
      }
    },
    onError: (err) => {
      toast({ title: "Upload error", description: errorToString(err), type: "error" });
    },
  });

  const clips = clipsQuery.data ?? [];

  const toggleSelect = (clipId: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(clipId)) next.delete(clipId);
      else next.add(clipId);
      return next;
    });
  };

  const toggleSelectAll = () => {
    if (selectedIds.size === clips.length) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(clips.map((c) => c.id)));
    }
  };

  const handleDownloadZip = async () => {
    const ids = Array.from(selectedIds);
    if (ids.length === 0) return;
    setDownloadingZip(true);
    try {
      const blob = await downloadClipsZip(ids);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `project-${projectId}-shorts.zip`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      toast({ title: "ZIP download started", type: "success" });
    } catch (err) {
      toast({ title: "ZIP export failed", description: errorToString(err), type: "error" });
    } finally {
      setDownloadingZip(false);
    }
  };

  if (projectQuery.isLoading) {
    return (
      <div className="space-y-6">
        <div className="h-8 w-56 bg-white/10 rounded animate-pulse" />
        <SkeletonClipGrid count={3} />
      </div>
    );
  }

  if (projectQuery.isError || !project) {
    return (
      <div className="card rounded-3xl p-8 text-center space-y-4">
        <AlertCircle className="w-10 h-10 text-red-400 mx-auto" />
        <h2 className="text-xl font-bold text-text">Project not found</h2>
        <p className="text-sm text-secondary">{errorToString(projectQuery.error)}</p>
        <Link to="/dashboard" className="btn-primary inline-block text-sm">
          Back to Dashboard
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="space-y-1">
          <Link to="/dashboard" className="inline-flex items-center gap-1.5 text-xs text-secondary hover:text-white mb-1">
            <ArrowLeft className="w-3.5 h-3.5" /> Back to Dashboard
          </Link>
          <h1 className="text-2xl font-bold text-text">{project.name}</h1>
          <p className="text-xs text-secondary font-mono">
            {project.source_type.toUpperCase()} • {project.clip_mode.toUpperCase()} mode •{" "}
            {formatDuration(project.duration_seconds)} • {formatFileSize(project.file_size_bytes)} •{" "}
            {clips.length} clips
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="flex items-center gap-2 bg-card border border-white/10 rounded-xl px-3 py-2">
            <Wand2 className="w-4 h-4 text-primary" />
            <select
              value={mode}
              onChange={(e) => setMode(e.target.value as "smart" | "fixed")}
              className="bg-transparent text-xs text-text font-medium focus:outline-none"
            >
              <option value="smart" className="bg-card">Smart Highlights</option>
              <option value="fixed" className="bg-card">Fixed Segments</option>
            </select>
          </div>
          <button
            onClick={() => processMutation.mutate()}
            disabled={processMutation.isPending || isJobActive}
            className="btn-primary py-2 px-4 text-sm flex items-center gap-2"
          >
            <Sparkles className="w-4 h-4" />
            {isJobActive ? "Processing…" : "Re-generate Clips"}
          </button>
          <button
            onClick={() => {
              projectQuery.refetch();
              clipsQuery.refetch();
              jobQuery.refetch();
            }}
            className="p-2.5 rounded-xl bg-white/5 border border-white/10 text-secondary hover:text-white"
            title="Refresh"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Live Job Progress */}
      {job && (isJobActive || job.status === "failed") && (
        <ProgressIndicator job={job} />
      )}

      {/* Multi-Select Toolbar */}
      {clips.length > 0 && (
        <div className="card rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button
              onClick={toggleSelectAll}
              className="flex items-center gap-2 text-sm text-text hover:text-primary transition-colors"
            >
              {selectedIds.size === clips.length ? (
                <CheckSquare className="w-4 h-4 text-primary" />
              ) : (
                <Square className="w-4 h-4 text-secondary" />
              )}
              <span>
                {selectedIds.size > 0
                  ? `${selectedIds.size} of ${clips.length} selected`
                  : "Select all clips"}
              </span>
            </button>
          </div>

          {selectedIds.size > 0 && (
            <div className="flex flex-wrap items-center gap-2">
              <button
                onClick={handleDownloadZip}
                disabled={downloadingZip}
                className="px-3.5 py-2 rounded-xl bg-white/5 hover:bg-white/10 text-xs font-medium text-text border border-white/10 flex items-center gap-1.5"
              >
                <Download className="w-3.5 h-3.5" />
                {downloadingZip ? "Zipping…" : "Download ZIP"}
              </button>
              <button
                onClick={() => {
                  const selected = clips.filter((c) => selectedIds.has(c.id));
                  setScheduleClips(selected);
                }}
                disabled={!channelQuery.data?.connected}
                className="px-3.5 py-2 rounded-xl bg-white/5 hover:bg-white/10 text-xs font-medium text-text border border-white/10 flex items-center gap-1.5 disabled:opacity-50"
              >
                <Calendar className="w-3.5 h-3.5 text-primary" /> Schedule Selected
              </button>
              <button
                onClick={() => uploadMutation.mutate({ clipIds: Array.from(selectedIds) })}
                disabled={!channelQuery.data?.connected || uploadMutation.isPending}
                className="btn-primary py-2 px-4 text-xs flex items-center gap-1.5 disabled:opacity-50"
              >
                <Upload className="w-3.5 h-3.5" />
                {uploadMutation.isPending ? "Uploading…" : "Upload Now"}
              </button>
            </div>
          )}
        </div>
      )}

      {/* Clips Grid */}
      {clipsQuery.isLoading ? (
        <SkeletonClipGrid count={3} />
      ) : clips.length === 0 ? (
        <div className="card rounded-3xl p-12 text-center text-secondary space-y-3">
          <Sparkles className="w-10 h-10 mx-auto opacity-30" />
          <p className="text-text font-medium">
            {isJobActive ? "FFmpeg & Whisper are generating your Shorts…" : "No clips generated yet."}
          </p>
          <p className="text-xs">
            {isJobActive
              ? "Progress updates live above every 2 seconds."
              : "Click Re-generate Clips above to start processing."}
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {clips.map((clip) => (
            <ShortCard
              key={clip.id}
              short={clip}
              selected={selectedIds.has(clip.id)}
              onToggleSelect={toggleSelect}
              onPreview={(c) => setPreviewClip(c)}
              onUpload={() => {
                if (!channelQuery.data?.connected) {
                  toast({ title: "Connect YouTube first", description: "Go to Settings to authorize your channel.", type: "error" });
                  return;
                }
                uploadMutation.mutate({ clipIds: [clip.id] });
              }}
              onSchedule={(c) => {
                if (!channelQuery.data?.connected) {
                  toast({ title: "Connect YouTube first", description: "Go to Settings to authorize your channel.", type: "error" });
                  return;
                }
                setScheduleClips([c]);
              }}
              onChanged={() => clipsQuery.refetch()}
            />
          ))}
        </div>
      )}

      <VideoPreviewModal clip={previewClip} onClose={() => setPreviewClip(null)} />
      <ScheduleModal
        open={scheduleClips.length > 0}
        clipCount={scheduleClips.length}
        defaultPrivacy={settingsQuery.data?.default_privacy_status || "private"}
        submitting={uploadMutation.isPending}
        onClose={() => setScheduleClips([])}
        onConfirm={(scheduledAt, privacy) =>
          uploadMutation.mutate({
            clipIds: scheduleClips.map((c) => c.id),
            scheduledAt,
            privacy,
          })
        }
      />
    </div>
  );
}
