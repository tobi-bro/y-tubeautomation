import { useState } from "react";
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
} from "lucide-react";
import { updateShort, deleteShort, downloadShort, type Short } from "@/lib/api";
import { errorToString } from "@/lib/error";
import { formatDuration } from "@/lib/utils";
import { useToast } from "@/hooks/useToast";

interface ShortCardProps {
  short: Short;
  onUpload?: () => void;
  onPreview?: (short: Short) => void;
  storageBase?: string;
}

export function ShortCard({ short, onUpload, onPreview }: ShortCardProps) {
  const { toast } = useToast();
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(short.title || "");
  const [description, setDescription] = useState(short.description || "");
  const [hashtags, setHashtags] = useState(short.hashtags || "");
  const [saving, setSaving] = useState(false);
  const [downloading, setDownloading] = useState(false);

  const thumbnailUrl = short.thumbnail_url || `/api/shorts/${short.id}/thumbnail`;
  const fileUrl = short.file_url || `/api/shorts/${short.id}/file`;

  const statusColor = (status: string) => {
    switch (status) {
      case "uploaded":
        return "bg-emerald-500/10 text-emerald-400 border border-emerald-400/20";
      case "failed":
        return "bg-red-500/10 text-red-400 border border-red-500/20";
      case "uploading":
        return "bg-amber-500/10 text-amber-400 border border-amber-500/20";
      default:
        return "bg-primary/10 text-primary border border-primary/20";
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await updateShort(short.id, { title, description, hashtags });
      setEditing(false);
      toast({ title: "Saved", type: "success" });
    } catch (err: any) {
      toast({ title: "Save failed", description: errorToString(err), type: "error" });
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!window.confirm("Delete this Short?")) return;
    try {
      await deleteShort(short.id);
      toast({ title: "Deleted", type: "success" });
      onUpload?.();
    } catch (err: any) {
      toast({ title: "Delete failed", type: "error" });
    }
  };

  const handlePreviewClick = () => {
    if (onPreview) {
      onPreview(short);
    } else {
      window.open(fileUrl, "_blank");
    }
  };

  const handleDownload = async () => {
    if (!short.file_path) return;
    setDownloading(true);
    try {
      const blob = await downloadShort(short.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `tobi-short-${String(short.part_number).padStart(3, "0")}.mp4`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      toast({ title: "Download started", type: "success" });
    } catch (err: any) {
      toast({ title: "Download failed", description: errorToString(err), type: "error" });
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="card rounded-3xl overflow-hidden flex flex-col border border-white/5 hover:border-primary/30 transition-all duration-300">
      <div
        className="relative h-64 overflow-hidden bg-white/5 cursor-pointer group"
        onClick={handlePreviewClick}
      >
        {thumbnailUrl ? (
          <img
            src={thumbnailUrl}
            alt={`Part ${short.part_number}`}
            className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
          />
        ) : (
          <div className="w-full h-full flex items-center justify-center text-secondary">
            <Play className="w-8 h-8 opacity-50" />
          </div>
        )}
        <div className="absolute inset-0 bg-black/40 opacity-0 group-hover:opacity-100 flex items-center justify-center transition-opacity">
          <div className="w-12 h-12 rounded-full bg-primary/90 text-white flex items-center justify-center shadow-lg transform group-hover:scale-110 transition-transform">
            <Play className="w-5 h-5 ml-0.5 fill-white" />
          </div>
        </div>
        <div className="absolute top-3 left-3 z-10 flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-black/70 backdrop-blur text-xs font-bold text-white border border-white/20">
          Part {short.part_number}
        </div>
        <div className="absolute bottom-3 right-3 z-10 flex items-center gap-1 px-2.5 py-1 rounded-lg bg-black/70 backdrop-blur text-xs font-bold text-white border border-white/20">
          <Clock className="w-3 h-3" /> {formatDuration(short.duration_seconds)}
        </div>
        {short.status === "failed" && (
          <div
            className="absolute top-3 right-3 z-10 flex items-center gap-1 px-2.5 py-1 rounded-lg bg-red-500/20 backdrop-blur text-xs font-bold text-red-400 border border-red-500/40"
            title={short.error_message || "Upload failed"}
          >
            <AlertCircle className="w-3 h-3" /> Failed
          </div>
        )}
        {short.youtube_video_id && (
          <div className="absolute bottom-3 left-3 z-10 flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-500/20 backdrop-blur text-xs font-bold text-emerald-400 border border-emerald-500/40">
            <CheckCircle className="w-3 h-3" /> Uploaded
          </div>
        )}
      </div>

      <div className="p-5 flex-1 flex flex-col">
        <div className="flex items-start justify-between gap-3 mb-3">
          <div className="flex-1">
            <p className="text-xs font-mono text-secondary mb-1">9:16 Short • Part {short.part_number}</p>
            {editing ? (
              <form onSubmit={handleSave} className="space-y-3">
                <input
                  className="input text-sm font-semibold"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Short Title"
                  autoFocus
                />
                <textarea
                  className="input text-sm min-h-[70px]"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Short Description"
                />
                <div className="flex flex-col sm:flex-row gap-2">
                  <input
                    className="input text-sm flex-1"
                    value={hashtags}
                    onChange={(e) => setHashtags(e.target.value)}
                    placeholder="#shorts #gaming"
                  />
                  <div className="flex gap-2">
                    <button
                      type="submit"
                      disabled={saving}
                      className="btn-primary px-4 py-2 text-sm"
                    >
                      {saving ? "…" : "Save"}
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setTitle(short.title || "");
                        setDescription(short.description || "");
                        setHashtags(short.hashtags || "");
                        setEditing(false);
                      }}
                      className="btn-ghost text-sm px-3 py-2"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              </form>
            ) : (
              <div className="space-y-1">
                <h4 className="font-semibold text-text text-balance line-clamp-2">{short.title || "Untitled Short"}</h4>
                {short.description && (
                  <p className="text-xs text-secondary line-clamp-2">{short.description}</p>
                )}
                {short.hashtags && (
                  <div className="flex flex-wrap gap-1.5 mt-2">
                    {short.hashtags.split(" ").filter(Boolean).map((tag) => (
                      <span key={tag} className="tag text-xs">
                        {tag}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
          <div className="flex items-center gap-1 shrink-0">
            <button
              onClick={() => setEditing((e) => !e)}
              className="p-2 rounded-xl text-secondary hover:text-primary hover:bg-primary/10 transition-colors"
              title="Edit Title & Description"
            >
              <Edit className="w-4 h-4" />
            </button>
            <button
              onClick={handlePreviewClick}
              className="p-2 rounded-xl text-primary hover:text-red-400 hover:bg-primary/10 transition-colors"
              title="Preview 9:16 Video"
            >
              <Play className="w-4 h-4" />
            </button>
            <button
              onClick={handleDownload}
              className="p-2 rounded-xl text-secondary hover:text-emerald-400 hover:bg-emerald-500/10 transition-colors"
              title="Download Short MP4"
            >
              <Download className="w-4 h-4" />
            </button>
            {short.youtube_video_id && short.youtube_url && (
              <a
                href={short.youtube_url}
                target="_blank"
                rel="noopener noreferrer"
                className="p-2 rounded-xl text-secondary hover:text-emerald-400 hover:bg-emerald-500/10 transition-colors"
                title="View on YouTube"
              >
                <ExternalLink className="w-4 h-4" />
              </a>
            )}
            <button
              onClick={handleDelete}
              className="p-2 rounded-xl text-white/40 hover:text-red-400 hover:bg-red-500/10 transition-colors"
              title="Delete Short"
            >
              <Trash2 className="w-4 h-4" />
            </button>
          </div>
        </div>

        {short.error_message && (
          <div className="mt-2 p-2 rounded-lg bg-red-500/10 border border-red-500/20 text-xs text-red-400">
            <span className="font-semibold">Error:</span> {short.error_message}
          </div>
        )}

        <div className="mt-auto pt-4 border-t border-white/5 flex items-center justify-between">
          <span
            className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium ${statusColor(short.status)}`}
          >
            {short.status.charAt(0).toUpperCase() + short.status.slice(1)}
          </span>
          {short.status !== "uploaded" && onUpload && (
            <button
              onClick={onUpload}
              className="text-xs font-semibold text-primary hover:text-red-400 flex items-center gap-1.5 transition-colors"
            >
              Upload to YouTube <Share2 className="w-3.5 h-3.5" />
            </button>
          )}
          {(short.status === "generated" || short.status === "uploaded") && short.file_path && (
            <button
              onClick={handleDownload}
              disabled={downloading}
              className={`text-xs font-semibold text-primary hover:text-red-400 flex items-center gap-1.5 transition-colors ${
                downloading ? "opacity-70 cursor-not-allowed" : ""
              }`}
            >
              {downloading ? "Downloading…" : "Download MP4"}
              <Download className="w-3.5 h-3.5" />
            </button>
          )}
          {short.status === "uploaded" && short.youtube_url && (
            <a
              href={short.youtube_url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-xs text-emerald-400 hover:underline flex items-center gap-1"
            >
              Live on YouTube <ExternalLink className="w-3 h-3" />
            </a>
          )}
        </div>
      </div>
    </div>
  );
}
