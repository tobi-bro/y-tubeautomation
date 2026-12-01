import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Film,
  CheckCircle,
  AlertCircle,
  Clock,
  Sparkles,
  Upload,
  PlayCircle,
  ExternalLink,
} from "lucide-react";
import { StatsCards, ProgressIndicator } from "@/components";
import { listVideos, listShorts, listJobs, getChannel, type Video, type Short, type Job } from "@/lib/api";
import { formatDuration } from "@/lib/utils";

export function DashboardPage() {
  const [videos, setVideos] = useState<Video[]>([]);
  const [shorts, setShorts] = useState<Short[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [channel, setChannel] = useState<{ connected: boolean; channel_title: string | null; channel_thumbnail: string | null } | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadData(true);
    const timer = setInterval(() => {
      loadData(false);
    }, 2500);
    return () => clearInterval(timer);
  }, []);

  async function loadData(initial: boolean = false) {
    try {
      const [v, s, j, ch] = await Promise.all([
        listVideos().catch(() => []),
        listShorts().catch(() => []),
        listJobs().catch(() => []),
        getChannel().catch(() => ({ connected: false, channel_title: null, channel_thumbnail: null })),
      ]);
      setVideos(Array.isArray(v) ? v : []);
      setShorts(Array.isArray(s) ? s : []);
      setJobs(Array.isArray(j) ? j : []);
      setChannel(ch as any);
    } catch (err) {
      console.error("[Dashboard] Error loading dashboard data:", err);
    } finally {
      if (initial) setLoading(false);
    }
  }

  const safeVideos = Array.isArray(videos) ? videos : [];
  const safeShorts = Array.isArray(shorts) ? shorts : [];
  const safeJobs = Array.isArray(jobs) ? jobs : [];

  const totalVideos = safeVideos.length;
  const totalShorts = safeShorts.length;
  const uploaded = safeShorts.filter((s) => s?.status === "uploaded").length;
  const failed = safeShorts.filter((s) => s?.status === "failed").length;
  const pending = safeJobs.filter((j) => j?.status === "pending" || j?.status === "running").length;

  const recentActivity = [...safeShorts, ...safeVideos]
    .map((item: any) => ({
      id: item?.id ?? Math.random(),
      title: item?.title || "Untitled",
      time: item?.created_at || "",
      type: "part_number" in (item || {}) ? "short" : "video",
    }))
    .filter((item) => Boolean(item.time))
    .sort((a, b) => String(b.time || "").localeCompare(String(a.time || "")))
    .slice(0, 5);

  const latestJob = safeJobs[0];

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="flex flex-col items-center gap-3 animate-pulse-slow">
          <div className="w-10 h-10 rounded-full border-4 border-primary/30 border-t-primary animate-[spin_1s_linear_infinite]" />
          <p className="text-secondary">Loading dashboard…</p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text">Dashboard</h1>
          <p className="text-secondary">Overview of your Shorts automation.</p>
        </div>
        <div className="flex gap-3">
          <Link
            to="/import"
            className="btn-primary px-5 py-2.5 flex items-center gap-2"
          >
            <Upload className="w-4 h-4" /> Import Video
          </Link>
        </div>
      </div>

      <StatsCards
        stats={[
          { icon: Film, label: "Videos processed", value: totalVideos, color: "bg-blue-500/10 text-blue-400 border-blue-400/20" },
          { icon: Sparkles, label: "Shorts generated", value: totalShorts, sub: "clips ready", color: "bg-purple-500/10 text-purple-400 border-purple-400/20" },
          { icon: CheckCircle, label: "Uploaded", value: uploaded, color: "bg-emerald-500/10 text-emerald-400 border-emerald-400/20" },
          { icon: AlertCircle, label: "Failed", value: failed, color: "bg-red-500/10 text-red-400 border-red-400/20" },
          { icon: Clock, label: "In queue", value: pending, color: "bg-amber-500/10 text-amber-400 border-amber-400/20" },
        ]}
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 card rounded-3xl p-0 overflow-hidden">
          <div className="p-5 border-b border-white/5">
            <h3 className="font-semibold text-text flex items-center gap-2">
              <Clock className="w-4 h-4 text-secondary" /> Processing queue
            </h3>
          </div>
          <div className="p-0">
            {latestJob ? (
              <div className="p-5">
                <ProgressIndicator job={latestJob} />
              </div>
            ) : (
              <div className="p-8 text-center text-secondary">
                <PlayCircle className="w-8 h-8 mx-auto mb-2 opacity-30" />
                <p>No processing jobs yet.</p>
                <p className="text-xs mt-1 text-secondary/70">Import a video to generate Shorts.</p>
              </div>
            )}
          </div>
        </div>

        <div className="card rounded-3xl p-5">
          <h3 className="font-semibold text-text mb-4">YouTube connection</h3>
          {channel?.connected ? (
            <div className="flex items-center gap-3 p-3 rounded-xl bg-emerald-500/10 border border-emerald-400/20 mb-4">
              <CheckCircle className="w-5 h-5 text-emerald-400 shrink-0" />
              <div>
                <p className="font-medium text-text">Connected: {channel.channel_title}</p>
                <p className="text-xs text-secondary">Uploads enabled</p>
              </div>
            </div>
          ) : (
            <div className="space-y-3">
              <p className="text-sm text-secondary mb-1">Connect your YouTube channel to enable automatic uploads.</p>
              <Link
                to="/settings"
                className="btn-primary w-full py-2.5 text-sm"
              >
                Connect channel
              </Link>
            </div>
          )}
          <h3 className="font-semibold text-text mb-3 text-xs uppercase tracking-wider text-secondary">Recent activity</h3>
          <div className="space-y-3">
            {recentActivity.length > 0 ? (
              recentActivity.map((item) => (
                <div key={item.id} className="flex items-start gap-3">
                  <div className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 ${item.type === "short" ? "bg-purple-500/10 text-purple-400" : "bg-blue-500/10 text-blue-400"}`}>
                    {item.type === "short" ? <Sparkles className="w-3 h-3" /> : <Film className="w-3 h-3" />}
                  </div>
                  <div>
                    <p className="text-sm text-text">{item.title}</p>
                    <p className="text-xs text-secondary">{new Date(item.time).toLocaleString()}</p>
                  </div>
                </div>
              ))
            ) : (
              <p className="text-sm text-secondary">No activity yet.</p>
            )}
          </div>
        </div>
      </div>

      <div className="card rounded-3xl p-5">
        <h3 className="font-semibold text-text mb-4 flex items-center gap-2">
          <ExternalLink className="w-4 h-4 text-secondary" /> Latest Shorts
        </h3>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-white/5">
                <th className="pb-3 text-xs text-secondary font-medium">#</th>
                <th className="pb-3 text-xs text-secondary font-medium">Title</th>
                <th className="pb-3 text-xs text-secondary font-medium">Duration</th>
                <th className="pb-3 text-xs text-secondary font-medium">Status</th>
                <th className="pb-3 text-xs text-secondary font-medium text-right">Action</th>
              </tr>
            </thead>
            <tbody>
              {shorts.slice(0, 6).map((short) => (
                <tr key={short.id} className="border-b border-white/5 hover:bg-white/3 transition-colors">
                  <td className="py-3 text-xs text-secondary font-mono">Part {short.part_number}</td>
                  <td className="py-3 text-sm text-text truncate max-w-xs">{short.title || "Untitled"}</td>
                  <td className="py-3 text-sm text-secondary font-mono">{formatDuration(short.duration_seconds)}</td>
                  <td className="py-3">
                    <span
                      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium ${short.status === "uploaded"
                        ? "bg-emerald-500/10 text-emerald-400 border border-emerald-400/20"
                        : short.status === "failed"
                          ? "bg-red-500/10 text-red-400 border border-red-500/20"
                          : short.status === "generated"
                            ? "bg-primary/10 text-primary border border-primary/20"
                            : "bg-white/10 text-secondary border border-white/10"
                        }`}
                    >
                      {(short.status || "pending").charAt(0).toUpperCase() + (short.status || "pending").slice(1)}
                    </span>
                  </td>
                  <td className="py-3 text-right">
                    {short.youtube_url && short.youtube_video_id ? (
                      <a
                        href={short.youtube_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-xs text-primary hover:underline"
                      >
                        View on YouTube <ExternalLink className="w-3 h-3 inline ml-1" />
                      </a>
                    ) : (
                      <span className="text-xs text-secondary">—</span>
                    )}
                  </td>
                </tr>
              ))}
              {shorts.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-8 text-center text-secondary">
                    No Shorts yet. Import a video and press Generate Shorts.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
