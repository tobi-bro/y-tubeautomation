import { Link } from "react-router-dom";
import { X, Download, Edit } from "lucide-react";
import { downloadClip, getClipFileUrl, type Clip } from "@/lib/api";
import { errorToString } from "@/lib/error";
import { formatDuration } from "@/lib/utils";
import { useToast } from "@/hooks/useToast";

interface VideoPreviewModalProps {
  clip: Clip | null;
  onClose: () => void;
}

export function VideoPreviewModal({ clip, onClose }: VideoPreviewModalProps) {
  const { toast } = useToast();
  if (!clip) return null;

  const handleDownload = async () => {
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
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="card rounded-3xl max-w-md w-full p-5 bg-card border border-white/10 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between mb-4">
          <div className="min-w-0 pr-2">
            <span className="text-xs font-mono text-primary uppercase">
              Part {clip.part_number} • {formatDuration(clip.duration_seconds)}
            </span>
            <h3 className="font-bold text-text truncate">{clip.title || `Part ${clip.part_number}`}</h3>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-secondary hover:text-white hover:bg-white/10 shrink-0"
            aria-label="Close preview"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="aspect-[9/16] max-h-[65vh] mx-auto bg-black rounded-2xl overflow-hidden border border-white/10 flex items-center justify-center">
          <video
            key={clip.id}
            src={getClipFileUrl(clip.id)}
            controls
            autoPlay
            playsInline
            className="w-full h-full object-contain"
          />
        </div>

        <div className="mt-4 flex items-center justify-between gap-2">
          <button
            onClick={handleDownload}
            className="btn-ghost text-sm flex items-center gap-1.5"
          >
            <Download className="w-4 h-4" /> Download MP4
          </button>
          <Link
            to={`/clips/${clip.id}`}
            onClick={onClose}
            className="btn-primary text-sm py-2 px-4 flex items-center gap-1.5"
          >
            <Edit className="w-4 h-4" /> Open Editor
          </Link>
        </div>
      </div>
    </div>
  );
}
