import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  RefreshCw,
  Upload,
  Download,
  Calendar,
  Film,
  CheckSquare,
  Square,
  PlusCircle,
} from "lucide-react";
import {
  ShortCard,
  SkeletonClipGrid,
  VideoPreviewModal,
  ScheduleModal,
} from "@/components";
import {
  listClips,
  listProjects,
  getChannel,
  getSettings,
  uploadClips,
  downloadClipsZip,
  type Clip,
} from "@/lib/api";
import { errorToString } from "@/lib/error";
import { useToast } from "@/hooks/useToast";

export function ClipsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialProject = searchParams.get("project") ? Number(searchParams.get("project")) : null;
  const [selectedProjectId, setSelectedProjectId] = useState<number | null>(initialProject);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [previewClip, setPreviewClip] = useState<Clip | null>(null);
  const [scheduleClips, setScheduleClips] = useState<Clip[]>([]);
  const [downloadingZip, setDownloadingZip] = useState(false);

  const queryClient = useQueryClient();
  const { toast } = useToast();

  const clipsQuery = useQuery({
    queryKey: ["clips", selectedProjectId],
    queryFn: () => listClips(selectedProjectId),
  });
  const projectsQuery = useQuery({ queryKey: ["projects"], queryFn: listProjects });
  const channelQuery = useQuery({ queryKey: ["youtube-channel"], queryFn: getChannel });
  const settingsQuery = useQuery({ queryKey: ["settings"], queryFn: getSettings });

  const uploadMutation = useMutation({
    mutationFn: (payload: { clipIds: number[]; scheduledAt?: string; privacy?: "private" | "unlisted" | "public" }) =>
      uploadClips({
        clip_ids: payload.clipIds,
        privacy_status: payload.privacy || settingsQuery.data?.default_privacy_status || "private",
        scheduled_at: payload.scheduledAt ?? null,
      }),
    onSuccess: (res) => {
      setScheduleClips([]);
      setSelectedIds(new Set());
      queryClient.invalidateQueries({ queryKey: ["clips"] });
      queryClient.invalidateQueries({ queryKey: ["uploads"] });
      const ok = res.results.filter((r) => r.status === "success" || r.status === "scheduled").length;
      const fail = res.results.filter((r) => r.status === "failed").length;
      if (ok > 0) toast({ title: `${ok} clip(s) queued/uploaded`, type: "success" });
      if (fail > 0) toast({ title: `${fail} upload(s) failed`, description: res.results.find((r) => r.status === "failed")?.error || undefined, type: "error" });
    },
    onError: (err) => toast({ title: "Upload failed", description: errorToString(err), type: "error" }),
  });

  const clips = clipsQuery.data ?? [];
  const projects = projectsQuery.data ?? [];

  const toggleSelect = (id: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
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
      a.download = "tobi-shorts-selected.zip";
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      toast({ title: "ZIP download started", type: "success" });
    } catch (err) {
      toast({ title: "ZIP download failed", description: errorToString(err), type: "error" });
    } finally {
      setDownloadingZip(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text">Clips Library</h1>
          <p className="text-secondary">Review, edit, ZIP export, upload, or schedule your 9:16 Shorts.</p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <select
            className="input py-2 text-sm max-w-xs"
            value={selectedProjectId || ""}
            onChange={(e) => {
              const val = e.target.value ? Number(e.target.value) : null;
              setSelectedProjectId(val);
              setSelectedIds(new Set());
              if (val) setSearchParams({ project: String(val) });
              else setSearchParams({});
            }}
          >
            <option value="">All Projects ({projects.length})</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>

          <button
            onClick={() => clipsQuery.refetch()}
            className="p-2.5 rounded-xl bg-white/5 border border-white/10 text-secondary hover:text-white"
            title="Refresh"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
      </div>

      {clips.length > 0 && (
        <div className="card rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
          <button
            onClick={() => {
              if (selectedIds.size === clips.length) setSelectedIds(new Set());
              else setSelectedIds(new Set(clips.map((c) => c.id)));
            }}
            className="flex items-center gap-2 text-sm text-text hover:text-primary"
          >
            {selectedIds.size === clips.length ? (
              <CheckSquare className="w-4 h-4 text-primary" />
            ) : (
              <Square className="w-4 h-4 text-secondary" />
            )}
            <span>{selectedIds.size > 0 ? `${selectedIds.size} selected` : "Select all"}</span>
          </button>

          {selectedIds.size > 0 && (
            <div className="flex flex-wrap items-center gap-2">
              <button
                onClick={handleDownloadZip}
                disabled={downloadingZip}
                className="px-3.5 py-2 rounded-xl bg-white/5 hover:bg-white/10 text-xs text-text border border-white/10 flex items-center gap-1.5"
              >
                <Download className="w-3.5 h-3.5" />
                {downloadingZip ? "Zipping…" : "Download ZIP"}
              </button>
              <button
                onClick={() => setScheduleClips(clips.filter((c) => selectedIds.has(c.id)))}
                disabled={!channelQuery.data?.connected}
                className="px-3.5 py-2 rounded-xl bg-white/5 hover:bg-white/10 text-xs text-text border border-white/10 flex items-center gap-1.5 disabled:opacity-50"
              >
                <Calendar className="w-3.5 h-3.5 text-primary" /> Schedule Selected
              </button>
              <button
                onClick={() => uploadMutation.mutate({ clipIds: Array.from(selectedIds) })}
                disabled={!channelQuery.data?.connected || uploadMutation.isPending}
                className="btn-primary py-2 px-4 text-xs flex items-center gap-1.5 disabled:opacity-50"
              >
                <Upload className="w-3.5 h-3.5" /> Upload Now
              </button>
            </div>
          )}
        </div>
      )}

      {clipsQuery.isLoading ? (
        <SkeletonClipGrid count={3} />
      ) : clips.length === 0 ? (
        <div className="card rounded-3xl p-12 text-center space-y-4">
          <Film className="w-10 h-10 mx-auto text-secondary opacity-40" />
          <h3 className="text-lg font-semibold text-text">No clips yet</h3>
          <p className="text-sm text-secondary">Create a project to start generating 9:16 Shorts.</p>
          <Link to="/projects/new" className="btn-primary inline-flex items-center gap-2 text-sm">
            <PlusCircle className="w-4 h-4" /> New Project
          </Link>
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
              onUpload={() => uploadMutation.mutate({ clipIds: [clip.id] })}
              onSchedule={(c) => setScheduleClips([c])}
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
