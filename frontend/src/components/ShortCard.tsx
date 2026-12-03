import { useState } from "react";
import { Link } from "react-router-dom";
import {
  Play,
  Download,
  Share2,
  Edit,
  CheckCircle,
  AlertCircle,
  Clock,
  ExternalLink,
  Trash2,
  Calendar,
  Sparkles,
  Sliders,
} from "lucide-react";
import {
  updateClip,
  deleteClip,
  downloadClip,
  getClipThumbnailUrl,
  type Clip,
} from "@/lib/api";
import { errorToString } from "@/lib/error";
import { formatDuration } from "@/lib/utils";
import { useToast } from "@/hooks/useToast";

interface ShortCardProps {
  short: Clip;
  selected?: boolean;
  onToggleSelect?: (id: number) => void;
  onUpload?: () => void;
  onSchedule?: (clip: Clip) => void;
  onPreview?: (clip: Clip) => void;
  onChanged?: () => void;
}

export function ShortCard({
  short: clip,
  selected = false,
  onToggleSelect,
  onUpload,
  onSchedule,
  onPreview,
  onChanged,
}: ShortCardProps) {
  const { toast } = useToast();
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(clip.title || "");
  const [description, setDescription] = useState(clip.description || "");
  const [tags, setTags] = useState(clip.tags || "");
  const [saving, setSaving] = useState(false);
  const [downloading, setDownloading] = useState(false);

  const thumbnailUrl = getClipThumbnailUrl(clip.id);

  const statusColor = (status: string) => {
    switch (status) {
      case "uploaded":
        return "bg-emerald-500/10 text-emerald-400 border border-emerald-400/20";
      case "failed":
        return "bg-red-500/10 text-red-400 border border-red-500/20";
      case "uploading":
        return "bg-amber-500/10 text-amber-400 border border-amber-500/20";
      case "pending":
        return "bg-blue-500/10 text-blue-400 border border-blue-400/20";
      default:
        return "bg-primary/10 text-primary border border-primary/20";
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await updateClip(clip.id, { title, description, tags });
      setEditing(false);
      toast({ title: "Clip updated", type: "success" });
      onChanged?.();
    } catch (err) {
      toast({ title: "Save failed", description: errorToString(err), type: "error" });
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!window.confirm("Delete this Short clip?")) return;
    try {
      await deleteClip(clip.id);
      toast({ title: "Clip deleted", type: "success" });
      onChanged?.();
    } catch (err) {
      toast({ title: "Delete failed", description: errorToString(err), type: "error" });
    }
  };

  const handleDownload = async () => {
    if (!clip.file_path) return;
    setDownloading(true);
    try {
      const blob = await downloadClip(clip.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `tobi-short-part-${String(clip.part_number).padStart(2, "0")}.mp4`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      toast({ title: "Download started", type: "success" });
    } catch (err) {
      toast({ title: "Download failed", description: errorToString(err), type: "error" });
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div
      className={`card rounded-3xl overflow-hidden p-0 flex flex-col transition-all ${selected ? "border-primary ring-1 ring-primary/50" : ""
        }`}
    >
      {/* Vertical 9:16 Thumbnail */}
      <div className="relative aspect-[9/16] max-h-72 w-full bg-black overflow-hidden group">
        <img
          src={thumbnailUrl}
          alt={clip.title || `Part ${clip.part_number}`}
          className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500"
          onError={(e) => {
            (e.currentTarget as HTMLImageElement).style.display = "none";
          }}
        />
        <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-black/40" />

        {/* Top-left selection + part badge */}
        <div className="absolute top-3 left-3 flex items-center gap-2">
          {onToggleSelect && (
            <input
              type="checkbox"
              checked={selected}
              onChange={() => onToggleSelect(clip.id)}
              className="w-4 h-4 rounded border-white/30 bg-black/70 text-primary focus:ring-primary cursor-pointer"
              aria-label={`Select Part ${clip.part_number}`}
            />
          )}
          <span className="px-2.5 py-1 rounded-full bg-black/70 backdrop-blur-md text-xs font-mono text-white border border-white/10">
            Part {clip.part_number}
          </span>
          {clip.score > 0 && (
            <span className="px-2 py-1 rounded-full bg-primary/20 backdrop-blur-md text-[11px] font-medium text-primary border border-primary/30 flex items-center gap-1">
              <Sparkles className="w-3 h-3" /> {clip.score}
            </span>
          )}
        </div>

        {/* Top-right duration badge */}
        <span className="absolute top-3 right-3 px-2.5 py-1 rounded-full bg-black/70 backdrop-blur-md text-xs font-mono text-white border border-white/10">
          {formatDuration(clip.duration_seconds)}
        </span>

        {/* Center Play overlay */}
        <button
          onClick={() => onPreview?.(clip)}
          className="absolute inset-0 flex items-center justify-center opacity-85 group-hover:opacity-100 transition-opacity"
          aria-label="Preview Short"
        >
          <span className="w-12 h-12 rounded-full bg-primary/90 hover:bg-primary flex items-center justify-center text-white shadow-xl transition-transform group-hover:scale-110">
            <Play className="w-5 h-5 fill-white ml-0.5" />
          </span>
        </button>

        {/* Bottom status pill */}
        <div className="absolute bottom-3 left-3 right-3 flex items-center justify-between gap-2">
          <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium ${statusColor(clip.status)}`}>
            {clip.status === "uploaded" && <CheckCircle className="w-3 h-3" />}
            {clip.status === "failed" && <AlertCircle className="w-3 h-3" />}
            {(clip.status === "uploading" || clip.status === "pending") && <Clock className="w-3 h-3" />}
            {clip.status.charAt(0).toUpperCase() + clip.status.slice(1)}
          </span>

          {clip.youtube_url && (
            <a
              href={clip.youtube_url}
              target="_blank"
              rel="noopener noreferrer"
              className="px-2.5 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 text-xs font-medium hover:bg-emerald-500/30 flex items-center gap-1 border border-emerald-400/20"
            >
              YouTube <ExternalLink className="w-3 h-3" />
            </a>
          )}
        </div>
      </div>

      {/* Card Body */}
      <div className="p-5 flex-1 flex flex-col justify-between space-y-4">
        {editing ? (
          <form onSubmit={handleSave} className="space-y-3">
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="input text-sm py-2"
              placeholder="Clip title"
              maxLength={100}
              required
            />
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="input text-xs py-2 min-h-[70px]"
              placeholder="Description"
            />
            <input
              type="text"
              value={tags}
              onChange={(e) => setTags(e.target.value)}
              className="input text-xs py-2"
              placeholder="#shorts #gaming"
            />
            <div className="flex gap-2 justify-end">
              <button
                type="button"
                onClick={() => setEditing(false)}
                className="px-3 py-1.5 rounded-lg text-xs text-secondary hover:text-white bg-white/5"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                className="btn-primary py-1.5 px-3 text-xs"
              >
                {saving ? "Saving…" : "Save"}
              </button>
            </div>
          </form>
        ) : (
          <div className="space-y-2">
            <h4 className="font-semibold text-text line-clamp-2 leading-snug">
              {clip.title || `Short Part ${clip.part_number}`}
            </h4>
            {clip.reason && (
              <p className="text-[11px] text-primary/90 line-clamp-1">{clip.reason}</p>
            )}
            <p className="text-xs text-secondary line-clamp-2">
              {clip.description || "No description yet."}
            </p>
            {clip.tags && (
              <p className="text-[11px] text-secondary/70 truncate font-mono">{clip.tags}</p>
            )}
            {clip.error_message && (
              <p className="text-xs text-red-400 bg-red-500/10 border border-red-500/20 rounded-lg p-2">
                {clip.error_message}
              </p>
            )}
          </div>
        )}

        {/* Action Footer */}
        <div className="pt-3 border-t border-white/5 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1">
            <button
              onClick={() => setEditing((v) => !v)}
              className="p-2 rounded-lg text-secondary hover:text-white hover:bg-white/5"
              title="Quick edit"
            >
              <Edit className="w-4 h-4" />
            </button>
            <Link
              to={`/clips/${clip.id}`}
              className="p-2 rounded-lg text-secondary hover:text-primary hover:bg-primary/10"
              title="Open Clip Editor (Trim & AI)"
            >
              <Sliders className="w-4 h-4" />
            </Link>
            <button
              onClick={handleDownload}
              disabled={downloading}
              className="p-2 rounded-lg text-secondary hover:text-white hover:bg-white/5"
              title="Download MP4"
            >
              <Download className="w-4 h-4" />
            </button>
            <button
              onClick={handleDelete}
              className="p-2 rounded-lg text-secondary hover:text-red-400 hover:bg-red-500/10"
              title="Delete clip"
            >
              <Trash2 className="w-4 h-4" />
            </button>
          </div>

          {!clip.youtube_video_id && (
            <div className="flex items-center gap-1.5">
              {onSchedule && (
                <button
                  onClick={() => onSchedule(clip)}
                  className="px-2.5 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 text-xs text-secondary hover:text-white border border-white/10 flex items-center gap-1"
                  title="Schedule upload"
                >
                  <Calendar className="w-3.5 h-3.5" />
                </button>
              )}
              {onUpload && (
                <button
                  onClick={onUpload}
                  disabled={clip.status === "uploading"}
                  className="btn-primary py-1.5 px-3 text-xs flex items-center gap-1.5"
                >
                  <Share2 className="w-3.5 h-3.5" />
                  {clip.status === "uploading" ? "Uploading…" : "Upload"}
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
