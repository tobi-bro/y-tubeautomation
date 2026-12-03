import { useState, useCallback, useRef } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  PlayCircle,
  FileUp,
  AlertCircle,
  Clock,
  Sparkles,
  ShieldCheck,
  Film,
  Trash2,
  ArrowRight,
  Wand2,
} from "lucide-react";
import {
  createProjectFromUrl,
  createProjectFromFile,
  listProjects,
  deleteProject,
  type Project,
} from "@/lib/api";
import { errorToString } from "@/lib/error";
import { isYouTubeUrl, formatDuration, formatFileSize } from "@/lib/utils";
import { useToast } from "@/hooks/useToast";

export function NewProjectPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [url, setUrl] = useState("");
  const [clipMode, setClipMode] = useState<"smart" | "fixed">("smart");
  const [clipDuration, setClipDuration] = useState<number>(90);
  const [authorized, setAuthorized] = useState(true);
  const [autoGenerate, setAutoGenerate] = useState(true);
  const [error, setError] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);

  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: listProjects,
  });

  const urlMutation = useMutation({
    mutationFn: createProjectFromUrl,
    onSuccess: (project) => {
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      toast({
        title: "Project created!",
        description: autoGenerate ? "Pipeline started automatically." : "Ready to process.",
        type: "success",
      });
      navigate(`/projects/${project.id}`);
    },
    onError: (err) => {
      const msg = errorToString(err);
      setError(msg);
      toast({ title: "Import failed", description: msg, type: "error" });
    },
  });

  const uploadMutation = useMutation({
    mutationFn: createProjectFromFile,
    onSuccess: (project) => {
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      toast({
        title: "Video uploaded!",
        description: autoGenerate ? "Processing pipeline started." : "Ready to process.",
        type: "success",
      });
      navigate(`/projects/${project.id}`);
    },
    onError: (err) => {
      const msg = errorToString(err);
      setError(msg);
      toast({ title: "Upload failed", description: msg, type: "error" });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: deleteProject,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      toast({ title: "Project deleted", type: "info" });
    },
    onError: (err) => {
      toast({ title: "Delete failed", description: errorToString(err), type: "error" });
    },
  });

  const isBusy = urlMutation.isPending || uploadMutation.isPending;

  const handleYouTubeSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    const trimmed = url.trim();
    if (!trimmed) {
      setError("Please paste a YouTube URL.");
      return;
    }
    if (!isYouTubeUrl(trimmed)) {
      setError("Please enter a valid YouTube video URL (youtube.com/watch?v=... or youtu.be/...).");
      return;
    }
    if (!authorized) {
      setError("Please confirm video ownership/authorization before importing.");
      return;
    }
    urlMutation.mutate({
      url: trimmed,
      auto_generate: autoGenerate,
      clip_duration_seconds: clipDuration,
      mode: clipMode,
    });
  };

  const handleFileSelected = useCallback((file: File | null) => {
    if (!file) return;
    const ext = file.name.split(".").pop()?.toLowerCase() || "";
    if (!["mp4", "mov", "mkv", "avi", "webm"].includes(ext)) {
      setError(`Unsupported file type '.${ext}'. Allowed: mp4, mov, mkv, avi, webm.`);
      return;
    }
    setError("");
    setSelectedFile(file);
  }, []);

  const handleUploadSubmit = () => {
    if (!selectedFile) {
      setError("Please choose a video file first.");
      return;
    }
    uploadMutation.mutate({
      file: selectedFile,
      auto_generate: autoGenerate,
      clip_duration_seconds: clipDuration,
      mode: clipMode,
    });
  };

  const recentProjects: Project[] = (projectsQuery.data ?? []).slice(0, 8);

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text">New Project</h1>
          <p className="text-secondary">
            Import a YouTube link or upload an MP4 to transcribe, find highlights, and render 9:16 captioned Shorts.
          </p>
        </div>

        {/* Mode & Duration Selector */}
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2 bg-card border border-white/10 rounded-xl px-3 py-2">
            <Wand2 className="w-4 h-4 text-primary" />
            <span className="text-xs text-secondary">Mode:</span>
            <select
              value={clipMode}
              onChange={(e) => setClipMode(e.target.value as "smart" | "fixed")}
              className="bg-transparent text-sm text-text font-medium focus:outline-none"
            >
              <option value="smart" className="bg-card">Smart AI Highlights</option>
              <option value="fixed" className="bg-card">Fixed Consecutive</option>
            </select>
          </div>

          <div className="flex items-center gap-2 bg-card border border-white/10 rounded-xl px-3 py-2">
            <Clock className="w-4 h-4 text-primary" />
            <span className="text-xs text-secondary">Length:</span>
            <select
              value={clipDuration}
              onChange={(e) => setClipDuration(Number(e.target.value))}
              className="bg-transparent text-sm text-text font-medium focus:outline-none"
            >
              <option value={60} className="bg-card">60 sec</option>
              <option value={90} className="bg-card">90 sec</option>
              <option value={120} className="bg-card">120 sec</option>
            </select>
          </div>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-2xl bg-red-500/10 border border-red-500/20 flex items-start gap-3 text-sm text-red-400">
          <AlertCircle className="w-5 h-5 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Card A: YouTube URL */}
        <div className="card rounded-3xl p-6 space-y-5">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-primary/10 border border-primary/20 flex items-center justify-center text-primary">
              <PlayCircle className="w-5 h-5" />
            </div>
            <div>
              <h3 className="font-semibold text-text">Import from YouTube URL</h3>
              <p className="text-xs text-secondary">Downloads highest quality stream via yt-dlp</p>
            </div>
          </div>

          <form onSubmit={handleYouTubeSubmit} className="space-y-4">
            <div className="space-y-2">
              <label className="text-sm font-medium text-secondary">YouTube Video URL</label>
              <input
                type="url"
                className="input"
                placeholder="https://www.youtube.com/watch?v=..."
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                disabled={isBusy}
              />
            </div>

            <label className="flex items-start gap-2.5 text-xs text-secondary cursor-pointer select-none">
              <input
                type="checkbox"
                checked={authorized}
                onChange={(e) => setAuthorized(e.target.checked)}
                className="mt-0.5 rounded border-white/20 bg-white/5 text-primary focus:ring-primary"
              />
              <span>
                I confirm I own or have explicit permission to process and republish this video.
              </span>
            </label>

            <label className="flex items-center gap-2.5 text-xs text-secondary cursor-pointer select-none">
              <input
                type="checkbox"
                checked={autoGenerate}
                onChange={(e) => setAutoGenerate(e.target.checked)}
                className="rounded border-white/20 bg-white/5 text-primary focus:ring-primary"
              />
              <span>Start transcription &amp; Shorts generation immediately</span>
            </label>

            <button
              type="submit"
              disabled={isBusy}
              className="btn-primary w-full py-3 flex items-center justify-center gap-2 font-semibold"
            >
              <Sparkles className="w-4 h-4" />
              {urlMutation.isPending ? "Downloading & Queuing…" : "GENERATE SHORTS"}
            </button>
          </form>
        </div>

        {/* Card B: Upload Video File */}
        <div className="card rounded-3xl p-6 space-y-5">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-blue-500/10 border border-blue-400/20 flex items-center justify-center text-blue-400">
              <FileUp className="w-5 h-5" />
            </div>
            <div>
              <h3 className="font-semibold text-text">Upload Video File</h3>
              <p className="text-xs text-secondary">MP4, MOV, MKV, AVI, WEBM (up to 2 GB)</p>
            </div>
          </div>

          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              handleFileSelected(e.dataTransfer.files?.[0] || null);
            }}
            onClick={() => fileInputRef.current?.click()}
            className={`border-2 border-dashed rounded-2xl p-8 text-center cursor-pointer transition-colors ${
              dragActive
                ? "border-primary bg-primary/10"
                : "border-white/10 hover:border-primary/50 bg-white/[0.02]"
            }`}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".mp4,.mov,.mkv,.avi,.webm,video/*"
              className="hidden"
              onChange={(e) => handleFileSelected(e.target.files?.[0] || null)}
            />
            <FileUp className="w-10 h-10 mx-auto mb-3 text-secondary" />
            {selectedFile ? (
              <div>
                <p className="font-semibold text-text text-sm">{selectedFile.name}</p>
                <p className="text-xs text-secondary mt-1">{formatFileSize(selectedFile.size)}</p>
              </div>
            ) : (
              <div>
                <p className="text-sm font-medium text-text">Drag &amp; drop video here, or click to browse</p>
                <p className="text-xs text-secondary mt-1">Original audio &amp; aspect ratio preserved</p>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={handleUploadSubmit}
            disabled={isBusy || !selectedFile}
            className={`btn-primary w-full py-3 flex items-center justify-center gap-2 font-semibold ${
              !selectedFile || isBusy ? "opacity-60 cursor-not-allowed" : ""
            }`}
          >
            <Sparkles className="w-4 h-4" />
            {uploadMutation.isPending ? "Uploading & Starting Pipeline…" : "UPLOAD & GENERATE SHORTS"}
          </button>
        </div>
      </div>

      {/* Pipeline Info Note */}
      <div className="p-4 rounded-2xl bg-white/5 border border-white/10 flex items-center gap-3 text-xs text-secondary">
        <ShieldCheck className="w-5 h-5 text-emerald-400 shrink-0" />
        <span>
          <strong>Smart Mode</strong> transcribes audio via Whisper, scores emotional peaks &amp; hooks, and cuts at sentence boundaries. <strong>Fixed Mode</strong> splits consecutively without skipping the final remainder.
        </span>
      </div>

      {/* Recent Projects Table */}
      <div className="card rounded-3xl p-6">
        <h3 className="font-semibold text-text mb-4 flex items-center gap-2">
          <Film className="w-4 h-4 text-primary" /> Existing Projects
        </h3>
        {recentProjects.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-white/5">
                  <th className="pb-3 text-xs text-secondary font-medium">Project</th>
                  <th className="pb-3 text-xs text-secondary font-medium">Mode</th>
                  <th className="pb-3 text-xs text-secondary font-medium">Duration</th>
                  <th className="pb-3 text-xs text-secondary font-medium">Clips</th>
                  <th className="pb-3 text-xs text-secondary font-medium">Status</th>
                  <th className="pb-3 text-xs text-secondary font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {recentProjects.map((proj) => (
                  <tr key={proj.id} className="border-b border-white/5 hover:bg-white/5">
                    <td className="py-3 text-sm font-medium text-text max-w-xs truncate">
                      <Link to={`/projects/${proj.id}`} className="hover:text-primary">
                        {proj.name}
                      </Link>
                    </td>
                    <td className="py-3 text-xs font-mono text-secondary uppercase">{proj.clip_mode}</td>
                    <td className="py-3 text-xs font-mono text-secondary">{formatDuration(proj.duration_seconds)}</td>
                    <td className="py-3 text-xs font-mono text-text">{proj.clip_count}</td>
                    <td className="py-3 text-xs font-mono text-secondary">{proj.latest_job_status || proj.status}</td>
                    <td className="py-3 text-right space-x-2">
                      <Link
                        to={`/projects/${proj.id}`}
                        className="inline-flex items-center gap-1 text-xs text-primary hover:underline"
                      >
                        Open <ArrowRight className="w-3 h-3" />
                      </Link>
                      <button
                        onClick={() => {
                          if (window.confirm(`Delete project "${proj.name}"?`)) {
                            deleteMutation.mutate(proj.id);
                          }
                        }}
                        className="p-1 text-secondary hover:text-red-400"
                        title="Delete project"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-sm text-secondary">No projects imported yet.</p>
        )}
      </div>
    </div>
  );
}
