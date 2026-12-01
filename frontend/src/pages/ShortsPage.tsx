import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  RefreshCw,
  Upload,
  PlayCircle,
  X,
  Download,
  Share2,
  ExternalLink,
  Film,
  Sparkles,
} from "lucide-react";
import { ShortCard } from "@/components/ShortCard";
import {
  listShorts,
  listVideos,
  listJobs,
  generateShorts,
  getChannel,
  uploadShorts,
  getSettings,
  updateSettings,
  downloadAllShorts,
  type Short,
  type Video,
  type Job,
  type Channel,
  type Settings,
} from "@/lib/api";
import { useToast } from "@/hooks/useToast";
import { errorToString } from "@/lib/error";
import { formatDuration } from "@/lib/utils";

export function ShortsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const sourceParam = searchParams.get("source");
  const initialSourceId = sourceParam ? Number(sourceParam) : null;

  const [shorts, setShorts] = useState<Short[]>([]);
  const [videos, setVideos] = useState<Video[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [channel, setChannel] = useState<Channel | null>(null);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [selectedVideoId, setSelectedVideoId] = useState<number | null>(initialSourceId);
  const [previewShort, setPreviewShort] = useState<Short | null>(null);
  const [uploading, setUploading] = useState<Set<number>>(new Set());
  const [generating, setGenerating] = useState(false);
  const [downloadingAll, setDownloadingAll] = useState(false);
  const { toast } = useToast();

  useEffect(() => {
    loadData();
  }, [selectedVideoId]);

  // Periodic polling if there are running jobs
  useEffect(() => {
    const timer = setInterval(async () => {
      try {
        const j = await listJobs();
        setJobs(j);
        const hasActive = j.some((job) => job.status === "pending" || job.status === "running");
        if (hasActive) {
          const s = await listShorts(selectedVideoId || undefined);
          setShorts(s);
        }
      } catch {}
    }, 2500);
    return () => clearInterval(timer);
  }, [selectedVideoId]);

  async function loadData() {
    try {
      const [shortsData, videosData, jobsData, channelData, settingsData] = await Promise.all([
        listShorts(selectedVideoId || undefined),
        listVideos(),
        listJobs(),
        getChannel().catch(() => ({ connected: false } as Channel)),
        getSettings().catch(() => null),
      ]);
      setShorts(shortsData);
      setVideos(videosData);
      setJobs(jobsData);
      setChannel(channelData);
      if (settingsData) setSettings(settingsData);
    } catch {}
  }

  const handleUploadSelected = async (ids: number[]) => {
    if (!channel?.connected) {
      toast({ title: "Connect YouTube first", description: "Visit Settings to connect your YouTube channel.", type: "error" });
      return;
    }
    setUploading((prev) => new Set([...prev, ...ids]));
    try {
      const { results } = await uploadShorts({
        short_ids: ids,
        privacy_status: settings?.default_privacy_status || "private",
      });
      results.forEach((r) => {
        if (r.status === "success") {
          toast({ title: "Short Uploaded!", description: `Part ${r.short_id} is now on YouTube`, type: "success" });
        } else {
          toast({ title: "Upload Failed", description: r.error || "Unknown error", type: "error" });
        }
      });
      loadData();
    } catch (err: any) {
      toast({ title: "Upload failed", description: errorToString(err), type: "error" });
    } finally {
      setUploading(new Set());
    }
  };

  const handleUploadAll = async () => {
    const pending = shorts.filter((s) => s.status !== "uploaded").map((s) => s.id);
    if (pending.length === 0) {
      toast({ title: "Nothing to upload", description: "All clips in this view are already uploaded.", type: "info" });
      return;
    }
    await handleUploadSelected(pending);
  };

  const handleToggleAutoUpload = async () => {
    if (!settings) return;
    const next = !settings.auto_upload;
    try {
      await updateSettings({ auto_upload: next });
      setSettings({ ...settings, auto_upload: next });
      toast({ title: `Auto-upload ${next ? "enabled" : "disabled"}`, type: "success" });
    } catch {}
  };

  const handleGenerateNow = async (videoId: number) => {
    setGenerating(true);
    try {
      await generateShorts(videoId, settings?.default_clip_duration_seconds || 90);
      toast({ title: "Shorts generation queued!", description: "FFmpeg is processing 90-second vertical clips in the background.", type: "success" });
      loadData();
    } catch (err: any) {
      toast({ title: "Generation failed", description: errorToString(err), type: "error" });
    } finally {
      setGenerating(false);
    }
  };

  const handleDownloadAll = async () => {
    if (!selectedVideoId) return;
    setDownloadingAll(true);
    try {
      const blob = await downloadAllShorts(selectedVideoId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "tobi-shorts-export.zip";
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      toast({ title: "ZIP download started", type: "success" });
    } catch (err: any) {
      toast({ title: "ZIP download failed", description: errorToString(err), type: "error" });
    } finally {
      setDownloadingAll(false);
    }
  };

  // Find active job for currently selected video
  const activeJob = selectedVideoId
    ? jobs.find((j) => j.source_video_id === selectedVideoId && (j.status === "pending" || j.status === "running"))
    : jobs.find((j) => j.status === "pending" || j.status === "running");

  const selectedVideo = videos.find((v) => v.id === selectedVideoId);

  const completedShorts = shorts.filter(
    (s) =>
      (s.status === "generated" || s.status === "uploaded") && s.file_path
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text">Shorts Studio</h1>
          <p className="text-secondary">Consecutive 9:16 vertical clips generated from long videos.</p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          {/* Source video filter dropdown */}
          <select
            className="input py-2 text-sm max-w-xs"
            value={selectedVideoId || ""}
            onChange={(e) => {
              const val = e.target.value ? Number(e.target.value) : null;
              setSelectedVideoId(val);
              if (val) setSearchParams({ source: String(val) });
              else setSearchParams({});
            }}
          >
            <option value="">All Videos ({videos.length})</option>
            {videos.map((v) => (
              <option key={v.id} value={v.id}>
                {v.title}
              </option>
            ))}
          </select>

          {channel?.connected ? (
            <button
              onClick={handleUploadAll}
              disabled={uploading.size > 0 || shorts.length === 0}
              className="btn-primary px-5 py-2.5 flex items-center gap-2"
            >
              <Upload className="w-4 h-4" /> Upload all pending
            </button>
          ) : (
            <Link
              to="/settings"
              className="btn-primary px-5 py-2.5 flex items-center gap-2 bg-white/10 hover:bg-white/20 text-white"
            >
              <Upload className="w-4 h-4" /> Connect YouTube
            </Link>
          )}

          {selectedVideoId && completedShorts.length > 0 && (
            <button
              onClick={handleDownloadAll}
              disabled={downloadingAll}
              className={`btn-primary px-5 py-2.5 flex items-center gap-2 ${
                downloadingAll ? "opacity-70 cursor-not-allowed" : ""
              }`}
              title="Download all completed Shorts as a ZIP"
            >
              <Download className="w-4 h-4" />
              {downloadingAll ? "Preparing ZIP…" : `Download All (${completedShorts.length})`}
            </button>
          )}

          <button
            onClick={loadData}
            className="p-2.5 rounded-xl bg-white/5 border border-white/10 text-secondary hover:text-white transition-colors"
            title="Refresh"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Active Processing Job Banner */}
      {activeJob && (
        <div className="p-5 rounded-3xl bg-primary/10 border border-primary/30 flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-2xl bg-primary/20 flex items-center justify-center text-primary animate-pulse">
              <Sparkles className="w-5 h-5" />
            </div>
            <div>
              <p className="font-semibold text-text">
                {activeJob.status === "running" ? "Generating YouTube Shorts…" : "Job queued…"}
              </p>
              <p className="text-xs text-secondary">
                {activeJob.total_clips > 0
                  ? `Completed ${activeJob.completed_clips} of ${activeJob.total_clips} clips (${activeJob.progress}%)`
                  : "Encoding vertical 1080x1920 video with blurred aspect-fit background…"}
              </p>
            </div>
          </div>
          <div className="w-full md:w-64 space-y-1.5">
            <div className="flex justify-between text-xs text-secondary">
              <span>Progress</span>
              <span>{activeJob.progress}%</span>
            </div>
            <div className="w-full h-2 rounded-full bg-white/10 overflow-hidden">
              <div
                className="h-full bg-primary transition-all duration-500 rounded-full"
                style={{ width: `${Math.max(activeJob.progress, 5)}%` }}
              />
            </div>
          </div>
        </div>
      )}

      {/* Auto-upload setting banner */}
      {channel?.connected && settings && (
        <div className="flex items-center gap-3 px-5 py-3.5 rounded-2xl bg-white/5 border border-white/10">
          <div className="relative w-10 h-5">
            <input
              type="checkbox"
              id="autoUploadCheck"
              checked={settings.auto_upload}
              onChange={handleToggleAutoUpload}
              className="relative appearance-none w-full h-full bg-white/10 rounded-full border border-white/20 cursor-pointer checked:bg-primary checked:border-primary after:absolute after:left-[2px] after:top-[2px] after:w-3 after:h-3 after:bg-white after:rounded-full after:transition after:checked:translate-x-[18px]"
            />
          </div>
          <label htmlFor="autoUploadCheck" className="flex-1 cursor-pointer">
            <p className="text-sm font-medium text-text">Automatic YouTube Uploads</p>
            <p className="text-xs text-secondary">
              Automatically upload each generated Short to "{channel.channel_title}" with {settings.default_privacy_status} privacy.
            </p>
          </label>
          <button
            onClick={handleToggleAutoUpload}
            className="text-xs font-semibold text-primary hover:text-red-400"
          >
            {settings.auto_upload ? "Disable" : "Enable"}
          </button>
        </div>
      )}

      {/* If a specific video is selected with 0 shorts and no active job, show generation CTA */}
      {selectedVideo && shorts.length === 0 && !activeJob && (
        <div className="card rounded-3xl p-12 text-center border border-white/10">
          <div className="w-16 h-16 rounded-2xl bg-primary/10 flex items-center justify-center mx-auto mb-4 text-primary">
            <Film className="w-8 h-8" />
          </div>
          <h3 className="text-lg font-bold text-text mb-1">{selectedVideo.title}</h3>
          <p className="text-sm text-secondary mb-6 max-w-md mx-auto">
            This video is imported ({formatDuration(selectedVideo.duration_seconds)}).
            Ready to split into consecutive 90-second vertical Shorts.
          </p>
          <button
            onClick={() => handleGenerateNow(selectedVideo.id)}
            disabled={generating}
            className="btn-primary px-8 py-3.5 text-base font-semibold"
          >
            {generating ? "Queuing…" : "GENERATE SHORTS NOW"}
          </button>
        </div>
      )}

      {/* Shorts Cards Grid */}
      {shorts.length === 0 && !selectedVideo ? (
        <div className="card rounded-3xl p-16 text-center border border-white/5">
          <div className="w-16 h-16 rounded-2xl bg-white/5 flex items-center justify-center mx-auto mb-4 text-secondary">
            <PlayCircle className="w-8 h-8 opacity-40" />
          </div>
          <h3 className="font-semibold text-text mb-2 text-lg">No Shorts generated yet</h3>
          <p className="text-secondary mb-6 text-sm max-w-md mx-auto">
            Import a long video via YouTube link or MP4 upload to automatically split it into consecutive 90-second vertical YouTube Shorts.
          </p>
          <Link to="/import" className="btn-primary px-6 py-3 inline-flex items-center gap-2">
            <Upload className="w-4 h-4" /> Import Video & Generate
          </Link>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
          {shorts.map((short) => (
            <ShortCard
              key={short.id}
              short={short}
              onUpload={() => handleUploadSelected([short.id])}
              onPreview={(s) => setPreviewShort(s)}
            />
          ))}
        </div>
      )}

      {/* 9:16 Vertical Video Preview Modal */}
      {previewShort && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-fade-in">
          <div className="relative w-full max-w-lg bg-[#18181B] border border-white/10 rounded-3xl overflow-hidden shadow-2xl flex flex-col">
            {/* Modal Header */}
            <div className="p-4 border-b border-white/10 flex items-center justify-between">
              <div>
                <span className="text-xs font-bold text-primary uppercase tracking-wider">
                  Part {previewShort.part_number} • 9:16 Short
                </span>
                <h3 className="font-semibold text-text text-sm truncate max-w-xs">
                  {previewShort.title || "Short Preview"}
                </h3>
              </div>
              <button
                onClick={() => setPreviewShort(null)}
                className="p-2 rounded-xl text-secondary hover:text-white hover:bg-white/10 transition-colors"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Video Player Container */}
            <div className="p-4 flex items-center justify-center bg-black/50">
              <video
                controls
                autoPlay
                playsInline
                src={previewShort.file_url || `/api/shorts/${previewShort.id}/file`}
                className="h-[65vh] max-w-full aspect-[9/16] rounded-2xl bg-black object-contain shadow-xl"
              />
            </div>

            {/* Modal Footer */}
            <div className="p-4 border-t border-white/10 flex items-center justify-between gap-3">
              <div className="text-xs text-secondary">
                Duration: {formatDuration(previewShort.duration_seconds)} • 1080x1920
              </div>
              <div className="flex items-center gap-2">
                <a
                  href={previewShort.file_url || `/api/shorts/${previewShort.id}/file`}
                  download={`short_part_${String(previewShort.part_number).padStart(2, "0")}.mp4`}
                  className="btn-ghost px-4 py-2 text-xs flex items-center gap-1.5"
                >
                  <Download className="w-3.5 h-3.5" /> Download
                </a>
                {channel?.connected && previewShort.status !== "uploaded" && (
                  <button
                    onClick={() => {
                      handleUploadSelected([previewShort.id]);
                      setPreviewShort(null);
                    }}
                    className="btn-primary px-4 py-2 text-xs flex items-center gap-1.5"
                  >
                    <Share2 className="w-3.5 h-3.5" /> Upload to YouTube
                  </button>
                )}
                {previewShort.youtube_url && (
                  <a
                    href={previewShort.youtube_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn-ghost px-4 py-2 text-xs text-emerald-400 flex items-center gap-1.5"
                  >
                    <ExternalLink className="w-3.5 h-3.5" /> Open on YouTube
                  </a>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
