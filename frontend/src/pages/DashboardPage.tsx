import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Film,
  CheckCircle,
  AlertCircle,
  Clock,
  Sparkles,
  PlusCircle,
  PlayCircle,
  ExternalLink,
  Calendar,
  ArrowRight,
  RefreshCw,
} from "lucide-react";
import { StatsCards, ProgressIndicator, SkeletonGrid, SkeletonCard } from "@/components";
import {
  listProjects,
  listClips,
  listJobs,
  listUploads,
  getChannel,
} from "@/lib/api";
import { formatDuration } from "@/lib/utils";
import { errorToString } from "@/lib/error";

export function DashboardPage() {
  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: listProjects,
    refetchInterval: 3000,
  });

  const clipsQuery = useQuery({
    queryKey: ["clips"],
    queryFn: () => listClips(),
    refetchInterval: 3000,
  });

  const jobsQuery = useQuery({
    queryKey: ["jobs"],
    queryFn: listJobs,
    refetchInterval: (query) => {
      const data = query.state.data;
      const hasActive = Array.isArray(data) && data.some((j) => j.status === "pending" || j.status === "running");
      return hasActive ? 2000 : 5000;
    },
  });

  const uploadsQuery = useQuery({
    queryKey: ["uploads"],
    queryFn: () => listUploads(),
    refetchInterval: 5000,
  });

  const channelQuery = useQuery({
    queryKey: ["youtube-channel"],
    queryFn: getChannel,
  });

  const isLoading = projectsQuery.isLoading || clipsQuery.isLoading || jobsQuery.isLoading;
  const hasError = projectsQuery.isError && clipsQuery.isError;

  const projects = projectsQuery.data ?? [];
  const clips = clipsQuery.data ?? [];
  const jobs = jobsQuery.data ?? [];
  const uploads = uploadsQuery.data ?? [];
  const channel = channelQuery.data;

  const uploadedCount = clips.filter((c) => c.status === "uploaded").length;
  const failedCount = clips.filter((c) => c.status === "failed").length;
  const scheduledCount = uploads.filter((u) => u.status === "scheduled").length;
  const activeJobs = jobs.filter((j) => j.status === "pending" || j.status === "running").length;
  const latestJob = jobs[0] ?? null;

  if (isLoading) {
    return (
      <div className="space-y-6">
        <div className="flex justify-between items-center">
          <div className="space-y-2 animate-pulse">
            <div className="h-7 w-40 bg-white/10 rounded" />
            <div className="h-4 w-64 bg-white/5 rounded" />
          </div>
        </div>
        <SkeletonGrid count={4} />
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2"><SkeletonCard /></div>
          <SkeletonCard />
        </div>
      </div>
    );
  }

  if (hasError) {
    return (
      <div className="card rounded-3xl p-8 text-center space-y-4 border-red-500/30">
        <AlertCircle className="w-10 h-10 text-red-400 mx-auto" />
        <h2 className="text-xl font-bold text-text">Failed to load dashboard</h2>
        <p className="text-sm text-secondary">{errorToString(projectsQuery.error)}</p>
        <button
          onClick={() => {
            projectsQuery.refetch();
            clipsQuery.refetch();
            jobsQuery.refetch();
          }}
          className="btn-primary inline-flex items-center gap-2 text-sm"
        >
          <RefreshCw className="w-4 h-4" /> Retry
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text">Dashboard</h1>
          <p className="text-secondary">Overview of your Shorts automation pipeline.</p>
        </div>
        <div className="flex flex-wrap gap-3">
          <Link to="/schedule" className="px-4 py-2.5 rounded-xl bg-white/5 hover:bg-white/10 text-sm text-text border border-white/10 flex items-center gap-2">
            <Calendar className="w-4 h-4 text-primary" /> Schedule ({scheduledCount})
          </Link>
          <Link to="/projects/new" className="btn-primary px-5 py-2.5 flex items-center gap-2">
            <PlusCircle className="w-4 h-4" /> New Project
          </Link>
        </div>
      </div>

      <StatsCards
        stats={[
          { icon: Film, label: "Projects", value: projects.length, color: "bg-blue-500/10 text-blue-400 border-blue-400/20" },
          { icon: Sparkles, label: "Clips generated", value: clips.length, sub: "9:16 ready", color: "bg-purple-500/10 text-purple-400 border-purple-400/20" },
          { icon: CheckCircle, label: "Uploaded", value: uploadedCount, color: "bg-emerald-500/10 text-emerald-400 border-emerald-400/20" },
          { icon: AlertCircle, label: "Failed", value: failedCount, color: "bg-red-500/10 text-red-400 border-red-400/20" },
          { icon: Clock, label: "Active jobs", value: activeJobs, color: "bg-amber-500/10 text-amber-400 border-amber-400/20" },
        ]}
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 card rounded-3xl p-0 overflow-hidden">
          <div className="p-5 border-b border-white/5 flex items-center justify-between">
            <h3 className="font-semibold text-text flex items-center gap-2">
              <Clock className="w-4 h-4 text-secondary" /> Processing queue
            </h3>
            {latestJob && (
              <Link to={`/projects/${latestJob.project_id}`} className="text-xs text-primary hover:underline flex items-center gap-1">
                View Project <ArrowRight className="w-3 h-3" />
              </Link>
            )}
          </div>
          <div>
            {latestJob ? (
              <div className="p-5">
                <ProgressIndicator job={latestJob} />
              </div>
            ) : (
              <div className="p-8 text-center text-secondary">
                <PlayCircle className="w-8 h-8 mx-auto mb-2 opacity-30" />
                <p>No processing jobs yet.</p>
                <p className="text-xs mt-1 text-secondary/70">Create a project to generate AI Shorts.</p>
              </div>
            )}
          </div>

          {/* Recent Projects list */}
          <div className="border-t border-white/5 p-5">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-secondary mb-3">Recent Projects</h4>
            {projects.length > 0 ? (
              <div className="space-y-2.5">
                {projects.slice(0, 4).map((proj) => (
                  <Link
                    key={proj.id}
                    to={`/projects/${proj.id}`}
                    className="flex items-center justify-between p-3 rounded-2xl bg-white/5 hover:bg-white/10 border border-white/5 transition-colors"
                  >
                    <div className="min-w-0 pr-3">
                      <p className="font-medium text-sm text-text truncate">{proj.name}</p>
                      <p className="text-xs text-secondary">
                        {proj.clip_mode.toUpperCase()} • {proj.clip_count} clips • {formatDuration(proj.duration_seconds)}
                      </p>
                    </div>
                    <span className="px-2.5 py-0.5 rounded-full text-xs font-mono bg-white/10 text-secondary shrink-0">
                      {proj.latest_job_status || proj.status}
                    </span>
                  </Link>
                ))}
              </div>
            ) : (
              <p className="text-sm text-secondary">No projects yet.</p>
            )}
          </div>
        </div>

        <div className="card rounded-3xl p-5 space-y-5">
          <div>
            <h3 className="font-semibold text-text mb-3">YouTube connection</h3>
            {channel?.connected ? (
              <div className="flex items-center gap-3 p-3 rounded-xl bg-emerald-500/10 border border-emerald-400/20">
                <CheckCircle className="w-5 h-5 text-emerald-400 shrink-0" />
                <div className="min-w-0">
                  <p className="font-medium text-text truncate">{channel.channel_title}</p>
                  <p className="text-xs text-secondary">
                    {channel.subscriber_count ? `${channel.subscriber_count} subscribers` : "Connected & ready"}
                  </p>
                </div>
              </div>
            ) : (
              <div className="space-y-3">
                <p className="text-sm text-secondary">Connect your YouTube channel to upload and schedule Shorts.</p>
                <Link to="/settings" className="btn-primary block text-center w-full py-2.5 text-sm">
                  Connect channel
                </Link>
              </div>
            )}
          </div>

          <div>
            <h3 className="font-semibold mb-3 text-xs uppercase tracking-wider text-secondary">Recent Clips</h3>
            <div className="space-y-3">
              {clips.slice(0, 5).map((clip) => (
                <Link
                  key={clip.id}
                  to={`/clips/${clip.id}`}
                  className="flex items-start gap-3 p-2 -mx-2 rounded-xl hover:bg-white/5 transition-colors"
                >
                  <div className="w-7 h-7 rounded-lg bg-purple-500/10 text-purple-400 flex items-center justify-center shrink-0">
                    <Sparkles className="w-3.5 h-3.5" />
                  </div>
                  <div className="min-w-0">
                    <p className="text-sm text-text truncate">{clip.title || `Part ${clip.part_number}`}</p>
                    <p className="text-xs text-secondary">
                      Score {clip.score} • {clip.status}
                    </p>
                  </div>
                </Link>
              ))}
              {clips.length === 0 && <p className="text-sm text-secondary">No clips generated yet.</p>}
            </div>
          </div>
        </div>
      </div>

      {/* Latest Clips Table */}
      <div className="card rounded-3xl p-5">
        <div className="flex items-center justify-between mb-4">
          <h3 className="font-semibold text-text flex items-center gap-2">
            <ExternalLink className="w-4 h-4 text-secondary" /> Latest Shorts
          </h3>
          <Link to="/clips" className="text-xs text-primary hover:underline">
            View all clips →
          </Link>
        </div>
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
              {clips.slice(0, 6).map((clip) => (
                <tr key={clip.id} className="border-b border-white/5 hover:bg-white/5 transition-colors">
                  <td className="py-3 text-xs text-secondary font-mono">Part {clip.part_number}</td>
                  <td className="py-3 text-sm text-text truncate max-w-xs">
                    <Link to={`/clips/${clip.id}`} className="hover:text-primary transition-colors">
                      {clip.title || "Untitled"}
                    </Link>
                  </td>
                  <td className="py-3 text-sm text-secondary font-mono">{formatDuration(clip.duration_seconds)}</td>
                  <td className="py-3">
                    <span
                      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium ${
                        clip.status === "uploaded"
                          ? "bg-emerald-500/10 text-emerald-400 border border-emerald-400/20"
                          : clip.status === "failed"
                            ? "bg-red-500/10 text-red-400 border border-red-500/20"
                            : clip.status === "generated"
                              ? "bg-primary/10 text-primary border border-primary/20"
                              : "bg-white/10 text-secondary border border-white/10"
                      }`}
                    >
                      {(clip.status || "pending").charAt(0).toUpperCase() + (clip.status || "pending").slice(1)}
                    </span>
                  </td>
                  <td className="py-3 text-right space-x-3">
                    <Link to={`/clips/${clip.id}`} className="text-xs text-secondary hover:text-white">
                      Edit
                    </Link>
                    {clip.youtube_url && clip.youtube_video_id && (
                      <a
                        href={clip.youtube_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-xs text-primary hover:underline"
                      >
                        YouTube <ExternalLink className="w-3 h-3 inline ml-0.5" />
                      </a>
                    )}
                  </td>
                </tr>
              ))}
              {clips.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-8 text-center text-secondary">
                    No Shorts yet. Start a New Project to generate clips.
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
