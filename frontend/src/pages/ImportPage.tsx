import { useState, useCallback, useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import {
  PlayCircle,
  FileUp,
  AlertCircle,
  Clock,
  Type,
  Upload,
  Sparkles,
  ShieldCheck,
  Film,
  Trash2,
} from "lucide-react";
import {
  importYouTube,
  importUpload,
  listVideos,
  generateShorts,
  deleteVideo,
  type Video,
} from "@/lib/api";
import { isYouTubeUrl, formatDuration, formatFileSize } from "@/lib/utils";
import { errorToString } from "@/lib/error";
import { useToast } from "@/hooks/useToast";

export function ImportPage() {
  const navigate = useNavigate();
  const { toast } = useToast();
  const [url, setUrl] = useState("");
  const [clipDuration, setClipDuration] = useState<number>(90);
  const [authorized, setAuthorized] = useState(true);
  const [autoGenerate, setAutoGenerate] = useState(true);
  const [loading, setLoading] = useState(false);
  const [statusText, setStatusText] = useState("");
  const [error, setError] = useState("");
  const [recent, setRecent] = useState<Video[]>([]);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);

  useEffect(() => {
    loadRecent();
  }, []);

  async function loadRecent() {
    try {
      const videos = await listVideos();
      setRecent(videos.slice(0, 8));
    } catch {}
  }

  const handleYouTubeImport = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    const trimmed = url.trim();
    if (!trimmed) {
      setError("Please paste a YouTube URL.");
      return;
    }
    if (!isYouTubeUrl(trimmed)) {
      setError("Please enter a valid YouTube video URL (e.g., https://www.youtube.com/watch?v=... or https://youtu.be/...).");
      return;
    }
    if (!authorized) {
      setError("Please confirm video ownership/authorization before importing.");
      return;
    }

    setLoading(true);
    setStatusText("Importing YouTube video & preparing consecutive 90s Shorts…");
    try {
      const video = await importYouTube(trimmed, autoGenerate, clipDuration);
      toast({
        title: "Video Imported Successfully!",
        description: autoGenerate
          ? `Queued for 90-second Shorts generation: ${video.title}`
          : `Imported: ${video.title}`,
        type: "success",
      });
      navigate(`/shorts?source=${video.id}`);
    } catch (err: any) {
      const detail = errorToString(err);
      setError(detail);
      toast({ title: "Import failed", description: detail, type: "error" });
    } finally {
      setLoading(false);
      setStatusText("");
    }
  };

  const handleFileSubmit = async () => {
    if (!selectedFile) {
      setError("Please select or drop an MP4 video file first.");
      return;
    }
    if (!authorized) {
      setError("Please confirm video ownership/authorization before proceeding.");
      return;
    }
    setError("");
    setLoading(true);
    setStatusText(`Uploading ${selectedFile.name} (${formatFileSize(selectedFile.size)})…`);
    try {
      const video = await importUpload(selectedFile, autoGenerate, clipDuration);
      toast({
        title: "Video Uploaded Successfully!",
        description: autoGenerate
          ? `Now generating 90s vertical Shorts: ${video.title}`
          : `Saved: ${video.title}`,
        type: "success",
      });
      navigate(`/shorts?source=${video.id}`);
    } catch (err: any) {
      const detail = errorToString(err);
      setError(detail);
      toast({ title: "Upload failed", description: detail, type: "error" });
    } finally {
      setLoading(false);
      setStatusText("");
    }
  };

  const handleDrop = useCallback(
    (acceptedFiles: File[], rejectedFiles: { file: File; reason: string }[]) => {
      if (rejectedFiles.length > 0) {
        setError(`File rejected: ${rejectedFiles.map((r) => r.reason).join(", ")}`);
        return;
      }
      if (!acceptedFiles.length) return;
      setError("");
      setSelectedFile(acceptedFiles[0]);
    },
    [],
  );

  const handleGenerateExisting = async (videoId: number) => {
    try {
      await generateShorts(videoId, clipDuration);
      toast({ title: "Generating Shorts…", description: "Job queued in background.", type: "success" });
      navigate(`/shorts?source=${videoId}`);
    } catch (err: any) {
      toast({ title: "Generation failed", description: errorToString(err), type: "error" });
    }
  };

  const handleDeleteVideo = async (videoId: number) => {
    if (!window.confirm("Delete this source video and all its generated Shorts?")) return;
    try {
      await deleteVideo(videoId);
      toast({ title: "Video deleted", type: "success" });
      loadRecent();
    } catch {
      toast({ title: "Failed to delete video", type: "error" });
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text">Import Video Source</h1>
          <p className="text-secondary">
            Paste a long YouTube video link or upload an MP4 file to automatically produce 9:16 Shorts.
          </p>
        </div>
      </div>

      {/* Global Configuration Options Banner */}
      <div className="card rounded-3xl p-5 border border-white/10 flex flex-col md:flex-row items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-6">
          <div>
            <label className="block text-xs font-semibold text-secondary uppercase tracking-wider mb-1.5">
              Clip Duration
            </label>
            <div className="flex items-center gap-1.5 bg-black/40 p-1 rounded-xl border border-white/10">
              {[60, 90, 120].map((dur) => (
                <button
                  key={dur}
                  type="button"
                  onClick={() => setClipDuration(dur)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
                    clipDuration === dur
                      ? "bg-primary text-white shadow-md"
                      : "text-secondary hover:text-white hover:bg-white/5"
                  }`}
                >
                  {dur}s {dur === 90 ? "(Default)" : ""}
                </button>
              ))}
            </div>
          </div>

          <div className="flex items-center gap-2 pt-4 md:pt-0">
            <input
              type="checkbox"
              id="autoGen"
              checked={autoGenerate}
              onChange={(e) => setAutoGenerate(e.target.checked)}
              className="w-4 h-4 rounded text-primary bg-black/40 border-white/20 focus:ring-primary focus:ring-offset-0 cursor-pointer"
            />
            <label htmlFor="autoGen" className="text-xs text-text font-medium cursor-pointer">
              Auto-generate consecutive Shorts immediately
            </label>
          </div>
        </div>

        <div className="flex items-center gap-2 pt-2 md:pt-0 border-t md:border-t-0 border-white/10 w-full md:w-auto">
          <input
            type="checkbox"
            id="authCheck"
            checked={authorized}
            onChange={(e) => setAuthorized(e.target.checked)}
            className="w-4 h-4 rounded text-primary bg-black/40 border-white/20 focus:ring-primary focus:ring-offset-0 cursor-pointer"
          />
          <label htmlFor="authCheck" className="text-xs text-secondary cursor-pointer">
            <ShieldCheck className="w-3.5 h-3.5 inline text-emerald-400 mr-1" />
            I verify I am authorized to process and publish clips from this source
          </label>
        </div>
      </div>

      {/* Import Methods Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Method A: YouTube URL */}
        <div className="card rounded-3xl p-8 flex flex-col justify-between border border-white/10 hover:border-red-500/30 transition-all">
          <div>
            <div className="flex items-center gap-3 mb-4">
              <div className="w-12 h-12 rounded-2xl bg-red-500/10 flex items-center justify-center text-red-500 shadow-inner">
                <PlayCircle className="w-6 h-6" />
              </div>
              <div>
                <h3 className="font-bold text-text text-lg">YouTube Video URL</h3>
                <p className="text-xs text-secondary">Authorized video import via URL</p>
              </div>
            </div>

            <p className="text-sm text-secondary mb-6 leading-relaxed">
              Paste the link of your long video. The system fetches the source file, calculates consecutive {clipDuration}-second segments (including any remaining remainder), and outputs vertical 9:16 Shorts.
            </p>

            <form onSubmit={handleYouTubeImport} className="space-y-4">
              <div className="relative">
                <input
                  type="text"
                  className="input pl-11 py-3 text-sm"
                  placeholder="https://www.youtube.com/watch?v=... or https://youtu.be/..."
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                  disabled={loading}
                />
                <div className="absolute left-3.5 top-1/2 -translate-y-1/2 text-secondary">
                  <Type className="w-4 h-4" />
                </div>
              </div>

              <button
                type="submit"
                disabled={loading || !url.trim()}
                className={`btn-primary w-full py-3.5 font-bold tracking-wide flex items-center justify-center gap-2 text-sm shadow-lg shadow-primary/20 ${
                  loading || !url.trim() ? "opacity-60 cursor-not-allowed" : ""
                }`}
              >
                <Sparkles className="w-4 h-4" />
                {loading ? "IMPORTING & PROCESSING…" : "GENERATE SHORTS FROM YOUTUBE"}
              </button>
            </form>
          </div>

          {loading && (
            <div className="mt-4 p-3 rounded-xl bg-white/5 border border-white/10 flex items-center gap-3">
              <div className="w-5 h-5 rounded-full border-2 border-primary border-t-transparent animate-spin shrink-0" />
              <p className="text-xs text-secondary">{statusText || "Processing video source…"}</p>
            </div>
          )}
        </div>

        {/* Method B: MP4 Upload */}
        <div className="card rounded-3xl p-8 flex flex-col justify-between border border-white/10 hover:border-purple-500/30 transition-all">
          <div>
            <div className="flex items-center gap-3 mb-4">
              <div className="w-12 h-12 rounded-2xl bg-purple-500/10 flex items-center justify-center text-purple-400 shadow-inner">
                <Upload className="w-6 h-6" />
              </div>
              <div>
                <h3 className="font-bold text-text text-lg">Upload Video File</h3>
                <p className="text-xs text-secondary">Direct MP4, MOV, MKV, WebM upload</p>
              </div>
            </div>

            <p className="text-sm text-secondary mb-6 leading-relaxed">
              Drag-and-drop gameplay or long-form videos up to 2 GB. Aspect-fit vertical rendering with blurred background padding ensures zero content crop.
            </p>

            <DropZone
              onDrop={handleDrop}
              loading={loading}
              selectedFile={selectedFile}
              onClear={() => setSelectedFile(null)}
            />

            {selectedFile && (
              <div className="mt-4">
                <button
                  type="button"
                  onClick={handleFileSubmit}
                  disabled={loading}
                  className={`btn-primary w-full py-3.5 font-bold tracking-wide flex items-center justify-center gap-2 text-sm shadow-lg shadow-primary/20 ${
                    loading ? "opacity-60 cursor-not-allowed" : ""
                  }`}
                >
                  <Sparkles className="w-4 h-4" />
                  {loading ? "UPLOADING & ENCODING…" : "GENERATE SHORTS FROM FILE"}
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-2xl bg-red-500/10 border border-red-500/30 text-sm text-red-400 flex items-center gap-3">
          <AlertCircle className="w-5 h-5 shrink-0" />
          <p>{error}</p>
        </div>
      )}

      {/* Recent Imports Table */}
      <div className="card rounded-3xl p-6 border border-white/10">
        <div className="flex items-center justify-between mb-4">
          <h3 className="font-bold text-text text-base flex items-center gap-2">
            <Clock className="w-4 h-4 text-secondary" /> Video Import History
          </h3>
          <span className="text-xs text-secondary">{recent.length} videos recorded</span>
        </div>

        {recent.length > 0 ? (
          <div className="divide-y divide-white/5">
            {recent.map((v) => (
              <div
                key={v.id}
                className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:bg-white/[0.02] px-3 rounded-xl transition-colors"
              >
                <div className="flex items-center gap-3 min-w-0">
                  <div className="w-9 h-9 rounded-xl bg-white/5 flex items-center justify-center shrink-0 text-secondary border border-white/5">
                    <Film className="w-4 h-4" />
                  </div>
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-text truncate max-w-md">{v.title}</p>
                    <p className="text-xs text-secondary flex items-center gap-2">
                      <span className="uppercase text-[10px] px-1.5 py-0.5 rounded bg-white/5 font-mono">
                        {v.source_type}
                      </span>
                      <span>{formatDuration(v.duration_seconds)}</span>
                      <span>•</span>
                      <span>{formatFileSize(v.file_size_bytes)}</span>
                      {v.shorts_count !== undefined && (
                        <>
                          <span>•</span>
                          <span className="text-primary font-semibold">
                            {v.shorts_count} Shorts
                          </span>
                        </>
                      )}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0 self-end sm:self-auto">
                  <button
                    onClick={() => handleGenerateExisting(v.id)}
                    className="btn-primary py-1.5 px-3.5 text-xs font-semibold"
                  >
                    Generate Shorts
                  </button>
                  <button
                    onClick={() => navigate(`/shorts?source=${v.id}`)}
                    className="btn-ghost py-1.5 px-3 text-xs"
                  >
                    View Shorts
                  </button>
                  <button
                    onClick={() => handleDeleteVideo(v.id)}
                    className="p-1.5 rounded-lg text-secondary hover:text-red-400 hover:bg-red-500/10 transition-colors"
                    title="Delete"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="py-8 text-center text-secondary text-sm">
            No video sources imported yet. Paste a link or upload an MP4 above.
          </div>
        )}
      </div>
    </div>
  );
}

interface DropZoneProps {
  onDrop: (accepted: File[], rejected: { file: File; reason: string }[]) => void;
  loading?: boolean;
  selectedFile: File | null;
  onClear: () => void;
}

function DropZone({ onDrop, selectedFile, onClear }: DropZoneProps) {
  const [active, setActive] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const onDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setActive(true);
  };
  const onDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    setActive(false);
  };
  const handleDragDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setActive(false);
    const files = Array.from(e.dataTransfer.files);
    validateAndSend(files);
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      validateAndSend(Array.from(e.target.files));
    }
  };

  function validateAndSend(files: File[]) {
    const allowed = ["mp4", "mov", "mkv", "avi", "webm"];
    const maxBytes = 2000 * 1024 * 1024;
    const accepted: File[] = [];
    const rejected: { file: File; reason: string }[] = [];

    files.forEach((file) => {
      const ext = file.name.split(".").pop()?.toLowerCase() || "";
      if (!allowed.includes(ext)) {
        rejected.push({ file, reason: `Format .${ext} not supported` });
      } else if (file.size > maxBytes) {
        rejected.push({ file, reason: "Exceeds 2 GB limit" });
      } else {
        accepted.push(file);
      }
    });

    onDrop(accepted, rejected);
  }

  return (
    <div>
      <input
        type="file"
        ref={fileInputRef}
        onChange={handleFileChange}
        accept="video/mp4,video/quicktime,video/x-matroska,video/webm"
        className="hidden"
      />

      {selectedFile ? (
        <div className="p-4 rounded-2xl bg-white/5 border border-primary/40 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-primary/20 text-primary flex items-center justify-center">
              <Film className="w-5 h-5" />
            </div>
            <div>
              <p className="text-sm font-semibold text-text truncate max-w-xs">{selectedFile.name}</p>
              <p className="text-xs text-secondary">{formatFileSize(selectedFile.size)}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClear}
            className="text-xs text-secondary hover:text-red-400 font-medium px-2 py-1"
          >
            Change
          </button>
        </div>
      ) : (
        <div
          onDragOver={onDragOver}
          onDragLeave={onDragLeave}
          onDrop={handleDragDrop}
          onClick={() => fileInputRef.current?.click()}
          className={`border-2 border-dashed rounded-2xl p-8 text-center cursor-pointer transition-all duration-300 ${
            active
              ? "border-primary bg-primary/10 scale-[1.01]"
              : "border-white/15 hover:border-white/30 bg-black/20"
          }`}
        >
          <div className="w-12 h-12 rounded-2xl bg-white/5 flex items-center justify-center mx-auto mb-3 text-secondary">
            <FileUp className="w-6 h-6 text-primary" />
          </div>
          <p className="text-sm font-semibold text-text mb-1">
            Drag & drop video file or <span className="text-primary underline">browse</span>
          </p>
          <p className="text-xs text-secondary">MP4, MOV, MKV, WebM up to 2 GB</p>
        </div>
      )}
    </div>
  );
}
