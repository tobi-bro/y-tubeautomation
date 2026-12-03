import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  Save,
  Sparkles,
  Upload,
  Calendar,
  Download,
  Trash2,
  Scissors,
  AlertCircle,
  ExternalLink,
} from "lucide-react";
import { ScheduleModal } from "@/components";
import {
  getClip,
  updateClip,
  regenerateClipMetadata,
  deleteClip,
  downloadClip,
  uploadClips,
  getChannel,
  getSettings,
  getClipFileUrl,
} from "@/lib/api";
import { errorToString } from "@/lib/error";
import { formatDuration } from "@/lib/utils";
import { useToast } from "@/hooks/useToast";

export function ClipEditorPage() {
  const { id } = useParams<{ id: string }>();
  const clipId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const videoRef = useRef<HTMLVideoElement>(null);

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [tags, setTags] = useState("");
  const [startTime, setStartTime] = useState(0);
  const [endTime, setEndTime] = useState(90);
  const [thumbSec, setThumbSec] = useState(1);
  const [scheduleOpen, setScheduleOpen] = useState(false);

  const clipQuery = useQuery({
    queryKey: ["clip", clipId],
    queryFn: () => getClip(clipId),
    enabled: Number.isFinite(clipId),
  });

  const channelQuery = useQuery({ queryKey: ["youtube-channel"], queryFn: getChannel });
  const settingsQuery = useQuery({ queryKey: ["settings"], queryFn: getSettings });

  const clip = clipQuery.data;

  useEffect(() => {
    if (!clip) return;
    setTitle(clip.title || "");
    setDescription(clip.description || "");
    setTags(clip.tags || "");
    setStartTime(clip.start_time ?? 0);
    setEndTime(clip.end_time ?? Math.max(1, clip.duration_seconds ?? 60));
    setThumbSec(clip.thumbnail_frame_seconds ?? 1);
  }, [clip]);

  const saveMutation = useMutation({
    mutationFn: () =>
      updateClip(clipId, {
        title,
        description,
        tags,
        start_time: startTime,
        end_time: endTime,
        thumbnail_frame_seconds: thumbSec,
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["clip", clipId], updated);
      queryClient.invalidateQueries({ queryKey: ["clips"] });
      queryClient.invalidateQueries({ queryKey: ["project-clips", updated.project_id] });
      toast({ title: "Clip changes saved!", type: "success" });
    },
    onError: (err) => {
      toast({ title: "Save failed", description: errorToString(err), type: "error" });
    },
  });

  const regenMutation = useMutation({
    mutationFn: (fields: Array<"titles" | "description" | "tags" | "thumbnail_frame">) =>
      regenerateClipMetadata(clipId, fields),
    onSuccess: (updated) => {
      queryClient.setQueryData(["clip", clipId], updated);
      toast({ title: "AI metadata regenerated!", type: "success" });
    },
    onError: (err) => {
      toast({ title: "Regeneration failed", description: errorToString(err), type: "error" });
    },
  });

  const uploadMutation = useMutation({
    mutationFn: (payload: { scheduledAt?: string; privacy?: "private" | "unlisted" | "public" }) =>
      uploadClips({
        clip_ids: [clipId],
        privacy_status: payload.privacy || settingsQuery.data?.default_privacy_status || "private",
        scheduled_at: payload.scheduledAt ?? null,
      }),
    onSuccess: (res) => {
      setScheduleOpen(false);
      queryClient.invalidateQueries({ queryKey: ["clip", clipId] });
      queryClient.invalidateQueries({ queryKey: ["uploads"] });
      const first = res.results[0];
      if (first?.status === "success") {
        toast({ title: "Uploaded to YouTube!", type: "success" });
      } else if (first?.status === "scheduled") {
        toast({ title: "Upload scheduled!", type: "success" });
      } else {
        toast({ title: "Upload failed", description: first?.error || "Error", type: "error" });
      }
    },
    onError: (err) => {
      toast({ title: "Upload failed", description: errorToString(err), type: "error" });
    },
  });

  const handleDownload = async () => {
    try {
      const blob = await downloadClip(clipId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `tobi-short-${clipId}.mp4`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      toast({ title: "Download started", type: "success" });
    } catch (err) {
      toast({ title: "Download failed", description: errorToString(err), type: "error" });
    }
  };

  const handleDelete = async () => {
    if (!window.confirm("Delete this clip permanently?")) return;
    try {
      const pid = clip?.project_id;
      await deleteClip(clipId);
      toast({ title: "Clip deleted", type: "info" });
      navigate(pid ? `/projects/${pid}` : "/clips");
    } catch (err) {
      toast({ title: "Delete failed", description: errorToString(err), type: "error" });
    }
  };

  if (clipQuery.isLoading) {
    return (
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 animate-pulse">
        <div className="lg:col-span-5 card h-[520px]" />
        <div className="lg:col-span-7 card h-[520px]" />
      </div>
    );
  }

  if (clipQuery.isError || !clip) {
    return (
      <div className="card rounded-3xl p-8 text-center space-y-4">
        <AlertCircle className="w-10 h-10 text-red-400 mx-auto" />
        <h2 className="text-xl font-bold text-text">Clip not found</h2>
        <p className="text-sm text-secondary">{errorToString(clipQuery.error)}</p>
        <Link to="/clips" className="btn-primary inline-block text-sm">
          Back to Clips
        </Link>
      </div>
    );
  }

  const maxBound = Math.max(endTime, (clip.end_time ?? 90) + 30, 120);
  const minBound = Math.max(0, (clip.start_time ?? 0) - 30);

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <Link
            to={`/projects/${clip.project_id}`}
            className="inline-flex items-center gap-1.5 text-xs text-secondary hover:text-white mb-1"
          >
            <ArrowLeft className="w-3.5 h-3.5" /> Back to Project
          </Link>
          <h1 className="text-2xl font-bold text-text">Clip Editor — Part {clip.part_number}</h1>
          <p className="text-xs text-secondary">
            Trim timeline, refine AI titles/descriptions/tags, and publish directly to YouTube.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={handleDownload}
            className="px-3.5 py-2 rounded-xl bg-white/5 hover:bg-white/10 text-xs text-text border border-white/10 flex items-center gap-1.5"
          >
            <Download className="w-4 h-4" /> Download
          </button>
          <button
            onClick={() => {
              if (!channelQuery.data?.connected) {
                toast({ title: "Connect YouTube first", description: "Authorize your channel in Settings.", type: "error" });
                return;
              }
              setScheduleOpen(true);
            }}
            className="px-3.5 py-2 rounded-xl bg-white/5 hover:bg-white/10 text-xs text-text border border-white/10 flex items-center gap-1.5"
          >
            <Calendar className="w-4 h-4 text-primary" /> Schedule
          </button>
          {clip.youtube_url ? (
            <a
              href={clip.youtube_url}
              target="_blank"
              rel="noopener noreferrer"
              className="btn-primary py-2 px-4 text-xs flex items-center gap-1.5 bg-emerald-600 hover:bg-emerald-700"
            >
              Live on YouTube <ExternalLink className="w-3.5 h-3.5" />
            </a>
          ) : (
            <button
              onClick={() => {
                if (!channelQuery.data?.connected) {
                  toast({ title: "Connect YouTube first", description: "Authorize your channel in Settings.", type: "error" });
                  return;
                }
                uploadMutation.mutate({});
              }}
              disabled={uploadMutation.isPending}
              className="btn-primary py-2 px-4 text-xs flex items-center gap-1.5"
            >
              <Upload className="w-4 h-4" />
              {uploadMutation.isPending ? "Uploading…" : "Upload Now"}
            </button>
          )}
          <button
            onClick={handleDelete}
            className="p-2 rounded-xl bg-red-500/10 hover:bg-red-500/20 text-red-400 border border-red-500/20"
            title="Delete clip"
          >
            <Trash2 className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left: 9:16 Video Player + Timeline Trim Slider */}
        <div className="lg:col-span-5 space-y-5">
          <div className="card rounded-3xl p-5 space-y-4">
            <div className="aspect-[9/16] max-h-[500px] mx-auto bg-black rounded-2xl overflow-hidden border border-white/10 flex items-center justify-center">
              <video
                ref={videoRef}
                key={clip.id}
                src={getClipFileUrl(clip.id)}
                controls
                playsInline
                className="w-full h-full object-contain"
              />
            </div>

            {/* Timeline Trim Slider */}
            <div className="p-4 rounded-2xl bg-white/5 border border-white/10 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-text flex items-center gap-1.5">
                  <Scissors className="w-3.5 h-3.5 text-primary" /> Timeline Trim
                </span>
                <span className="text-xs font-mono text-secondary">
                  {formatDuration(Math.max(0, endTime - startTime))} selected
                </span>
              </div>

              <div className="space-y-2">
                <div className="flex items-center justify-between text-xs text-secondary">
                  <span>Start: {formatDuration(startTime)}</span>
                  <span>End: {formatDuration(endTime)}</span>
                </div>
                <div className="space-y-2">
                  <label className="text-[11px] text-secondary block">Start Time (sec)</label>
                  <input
                    type="range"
                    min={minBound}
                    max={Math.max(minBound + 1, endTime - 1)}
                    value={startTime}
                    onChange={(e) => {
                      const val = Number(e.target.value);
                      setStartTime(val);
                      if (videoRef.current && clip.start_time != null) {
                        videoRef.current.currentTime = Math.max(0, val - clip.start_time);
                      }
                    }}
                    className="w-full accent-primary cursor-pointer"
                  />
                  <label className="text-[11px] text-secondary block">End Time (sec)</label>
                  <input
                    type="range"
                    min={startTime + 1}
                    max={maxBound}
                    value={endTime}
                    onChange={(e) => setEndTime(Number(e.target.value))}
                    className="w-full accent-primary cursor-pointer"
                  />
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Right: Inline Metadata & AI Options */}
        <div className="lg:col-span-7 space-y-5">
          <div className="card rounded-3xl p-6 space-y-5">
            <div className="flex items-center justify-between">
              <h3 className="font-semibold text-text">Metadata &amp; AI Copy</h3>
              <button
                type="button"
                onClick={() => regenMutation.mutate(["titles", "description", "tags", "thumbnail_frame"])}
                disabled={regenMutation.isPending}
                className="px-3 py-1.5 rounded-xl bg-primary/10 hover:bg-primary/20 text-primary border border-primary/30 text-xs font-medium flex items-center gap-1.5"
              >
                <Sparkles className="w-3.5 h-3.5" />
                {regenMutation.isPending ? "Regenerating…" : "Regenerate All AI"}
              </button>
            </div>

            {/* AI Title Options Chips */}
            {clip.title_options && clip.title_options.length > 0 && (
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs text-secondary">AI Title Options (click to apply)</span>
                  <button
                    type="button"
                    onClick={() => regenMutation.mutate(["titles"])}
                    className="text-[11px] text-primary hover:underline"
                  >
                    Regenerate titles
                  </button>
                </div>
                <div className="flex flex-wrap gap-2">
                  {clip.title_options.map((opt, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => setTitle(opt)}
                      className={`text-left text-xs px-3 py-1.5 rounded-xl border transition-colors ${
                        title === opt
                          ? "bg-primary/20 border-primary text-white"
                          : "bg-white/5 border-white/10 text-secondary hover:text-white"
                      }`}
                    >
                      {opt}
                    </button>
                  ))}
                </div>
              </div>
            )}

            <div className="space-y-2">
              <div className="flex justify-between text-xs">
                <label className="font-medium text-secondary">Title (under 100 chars)</label>
                <span className={`font-mono ${title.length > 100 ? "text-red-400" : "text-secondary"}`}>
                  {title.length}/100
                </span>
              </div>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                maxLength={100}
                className="input"
                placeholder="Hook-driven YouTube Shorts title"
              />
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between text-xs">
                <label className="font-medium text-secondary">Description</label>
                <button
                  type="button"
                  onClick={() => regenMutation.mutate(["description"])}
                  className="text-primary hover:underline"
                >
                  Regenerate description
                </button>
              </div>
              <textarea
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                rows={4}
                className="input text-sm"
                placeholder="Write a hook + #Shorts description..."
              />
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between text-xs">
                <label className="font-medium text-secondary">Tags &amp; Hashtags</label>
                <button
                  type="button"
                  onClick={() => regenMutation.mutate(["tags"])}
                  className="text-primary hover:underline"
                >
                  Regenerate tags
                </button>
              </div>
              <input
                type="text"
                value={tags}
                onChange={(e) => setTags(e.target.value)}
                className="input text-sm font-mono"
                placeholder="#shorts #gaming viral highlights"
              />
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between text-xs">
                <label className="font-medium text-secondary">Thumbnail Frame Timestamp (seconds)</label>
                <button
                  type="button"
                  onClick={() => regenMutation.mutate(["thumbnail_frame"])}
                  className="text-primary hover:underline"
                >
                  Suggest frame
                </button>
              </div>
              <input
                type="number"
                min={0}
                value={thumbSec}
                onChange={(e) => setThumbSec(Number(e.target.value))}
                className="input text-sm w-40"
              />
            </div>

            <div className="pt-2 flex justify-end">
              <button
                type="button"
                onClick={() => saveMutation.mutate()}
                disabled={saveMutation.isPending}
                className="btn-primary py-3 px-6 flex items-center gap-2 font-semibold"
              >
                <Save className="w-4 h-4" />
                {saveMutation.isPending ? "Saving…" : "Save Changes"}
              </button>
            </div>
          </div>
        </div>
      </div>

      <ScheduleModal
        open={scheduleOpen}
        clipCount={1}
        defaultPrivacy={settingsQuery.data?.default_privacy_status || "private"}
        submitting={uploadMutation.isPending}
        onClose={() => setScheduleOpen(false)}
        onConfirm={(scheduledAt, privacy) => uploadMutation.mutate({ scheduledAt, privacy })}
      />
    </div>
  );
}
