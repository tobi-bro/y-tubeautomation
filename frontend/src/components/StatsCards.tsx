import {
  CheckCircle,
  AlertCircle,
  Clock,
} from "lucide-react";

type Stat = {
  icon: React.ElementType;
  label: string;
  value: string | number;
  sub?: string;
  color: string;
};

export function StatsCards({ stats }: { stats: Stat[] }) {
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-4">
      {stats.map((stat) => (
        <div key={stat.label} className="card p-5 rounded-2xl">
          <div className="flex items-center gap-3">
            <div className={`w-10 h-10 rounded-xl flex items-center justify-center ${stat.color}`}>
              <stat.icon className="w-5 h-5" />
            </div>
            <div>
              <p className="text-xs text-secondary">{stat.label}</p>
              <p className="font-bold text-xl text-text">{stat.value}</p>
              {stat.sub && <p className="text-xs text-secondary mt-0.5">{stat.sub}</p>}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

export function ProgressIndicator({ job }: { job: { status: string; progress: number; total_clips: number; completed_clips: number; error_message: string | null } | null }) {
  if (!job) return null;
  const Icon =
    job.status === "completed" ? CheckCircle :
    job.status === "failed" ? AlertCircle : Clock;
  const color =
    job.status === "completed" ? "bg-emerald-500/10 text-emerald-400 border-emerald-400/20" :
    job.status === "failed" ? "bg-red-500/10 text-red-400 border-red-400/20" :
    "bg-primary/10 text-primary border-primary/20";

  return (
    <div className="card p-5 rounded-2xl">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2.5">
          <div className={`w-8 h-8 rounded-full flex items-center justify-center ${color}`}>
            <Icon className="w-4 h-4" />
          </div>
          <span className="font-semibold text-text">Processing job</span>
        </div>
        <span className={`text-xs font-mono text-text ${job.status === "completed" ? "text-emerald-400" : job.status === "failed" ? "text-red-400" : "text-secondary"}`}>
          {job.status.toUpperCase()}
        </span>
      </div>
      <div className="w-full bg-white/10 rounded-full h-2.5 overflow-hidden mb-2">
        <div className={`bg-primary h-full rounded-full transition-all duration-500`} style={{ width: `${job.progress}%` }} />
      </div>
      <div className="flex justify-between text-xs text-secondary mb-3">
        <span>{job.completed_clips} / {job.total_clips} clips</span>
        <span>{job.progress}%</span>
      </div>
      {job.error_message && (
        <div className="text-xs text-red-400 bg-red-500/10 rounded-lg p-3 border border-red-500/20">
          {job.error_message}
        </div>
      )}
    </div>
  );
}
