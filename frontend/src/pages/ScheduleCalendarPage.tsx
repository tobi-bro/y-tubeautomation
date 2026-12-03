import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Calendar,
  Clock,
  RefreshCw,
  Trash2,
  CheckCircle,
  AlertCircle,
  ExternalLink,
  RotateCcw,
} from "lucide-react";
import {
  getDailyQueue,
  setDailyQueue,
  listUploads,
  cancelScheduledUpload,
  retryFailedUploads,
  listClips,
  type UploadRecordItem,
} from "@/lib/api";
import { errorToString } from "@/lib/error";
import { useToast } from "@/hooks/useToast";

export function ScheduleCalendarPage() {
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const [enabled, setEnabled] = useState(false);
  const [hour, setHour] = useState(18);
  const [minute, setMinute] = useState(0);
  const [privacy, setPrivacy] = useState<"private" | "unlisted" | "public">("private");
  const [statusFilter, setStatusFilter] = useState<string>("all");

  const queueQuery = useQuery({ queryKey: ["daily-queue"], queryFn: getDailyQueue });
  const uploadsQuery = useQuery({
    queryKey: ["uploads"],
    queryFn: () => listUploads(),
    refetchInterval: 5000,
  });
  const clipsQuery = useQuery({ queryKey: ["clips"], queryFn: () => listClips() });

  useEffect(() => {
    if (!queueQuery.data) return;
    setEnabled(queueQuery.data.enabled);
    setHour(queueQuery.data.hour);
    setMinute(queueQuery.data.minute);
    setPrivacy(queueQuery.data.privacy_status);
  }, [queueQuery.data]);

  const saveQueueMutation = useMutation({
    mutationFn: () => setDailyQueue({ enabled, hour, minute, privacy_status: privacy }),
    onSuccess: (data) => {
      queryClient.setQueryData(["daily-queue"], data);
      toast({
        title: data.enabled ? "Daily 6 PM queue enabled!" : "Daily queue paused",
        type: "success",
      });
    },
    onError: (err) => toast({ title: "Save failed", description: errorToString(err), type: "error" }),
  });

  const cancelMutation = useMutation({
    mutationFn: cancelScheduledUpload,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["uploads"] });
      queryClient.invalidateQueries({ queryKey: ["clips"] });
      toast({ title: "Scheduled upload cancelled", type: "info" });
    },
    onError: (err) => toast({ title: "Cancel failed", description: errorToString(err), type: "error" }),
  });

  const retryMutation = useMutation({
    mutationFn: retryFailedUploads,
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["uploads"] });
      queryClient.invalidateQueries({ queryKey: ["clips"] });
      const ok = res.results.filter((r) => r.status === "success").length;
      toast({ title: `Retried failed uploads (${ok} succeeded)`, type: ok > 0 ? "success" : "info" });
    },
    onError: (err) => toast({ title: "Retry failed", description: errorToString(err), type: "error" }),
  });

  const uploads = uploadsQuery.data ?? [];
  const clipsMap = new Map((clipsQuery.data ?? []).map((c) => [c.id, c]));

  const filtered =
    statusFilter === "all" ? uploads : uploads.filter((u) => u.status === statusFilter);

  // Group uploads by date (scheduled_at or created_at)
  const grouped = filtered.reduce<Record<string, UploadRecordItem[]>>((acc, item) => {
    const rawDate = item.scheduled_at || item.created_at;
    const dayKey = rawDate ? new Date(rawDate).toLocaleDateString() : "Unscheduled";
    if (!acc[dayKey]) acc[dayKey] = [];
    acc[dayKey].push(item);
    return acc;
  }, {});

  const failedCount = uploads.filter((u) => u.status === "failed").length;

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text">Schedule Calendar</h1>
          <p className="text-secondary">
            Automate daily YouTube Shorts posting or manage scheduled upload slots.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          {failedCount > 0 && (
            <button
              onClick={() => retryMutation.mutate()}
              disabled={retryMutation.isPending}
              className="btn-primary py-2 px-4 text-xs flex items-center gap-1.5"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              {retryMutation.isPending ? "Retrying…" : `Retry Failed (${failedCount})`}
            </button>
          )}
          <button
            onClick={() => {
              queueQuery.refetch();
              uploadsQuery.refetch();
            }}
            className="p-2.5 rounded-xl bg-white/5 border border-white/10 text-secondary hover:text-white"
            title="Refresh"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Daily Queue Config Card */}
      <div className="card rounded-3xl p-6 space-y-5">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-primary/10 border border-primary/20 flex items-center justify-center text-primary">
              <Clock className="w-5 h-5" />
            </div>
            <div>
              <h3 className="font-semibold text-text">Daily Auto-Post Queue</h3>
              <p className="text-xs text-secondary">
                Automatically post one ready clip every day at your chosen time (default 6:00 PM UTC).
              </p>
            </div>
          </div>

          <label className="inline-flex items-center gap-2.5 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={enabled}
              onChange={(e) => setEnabled(e.target.checked)}
              className="w-4 h-4 rounded border-white/20 bg-white/5 text-primary focus:ring-primary"
            />
            <span className="text-sm font-medium text-text">
              {enabled ? "Queue Active" : "Queue Paused"}
            </span>
          </label>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 items-end">
          <div className="space-y-1.5">
            <label className="text-xs text-secondary">Hour (0–23 UTC)</label>
            <input
              type="number"
              min={0}
              max={23}
              value={hour}
              onChange={(e) => setHour(Number(e.target.value))}
              className="input text-sm"
            />
          </div>
          <div className="space-y-1.5">
            <label className="text-xs text-secondary">Minute (0–59)</label>
            <input
              type="number"
              min={0}
              max={59}
              value={minute}
              onChange={(e) => setMinute(Number(e.target.value))}
              className="input text-sm"
            />
          </div>
          <div className="space-y-1.5">
            <label className="text-xs text-secondary">Privacy Status</label>
            <select
              value={privacy}
              onChange={(e) => setPrivacy(e.target.value as "private" | "unlisted" | "public")}
              className="input text-sm"
            >
              <option value="private">Private</option>
              <option value="unlisted">Unlisted</option>
              <option value="public">Public</option>
            </select>
          </div>
          <button
            onClick={() => saveQueueMutation.mutate()}
            disabled={saveQueueMutation.isPending}
            className="btn-primary py-2.5 px-5 text-sm font-semibold"
          >
            {saveQueueMutation.isPending ? "Saving…" : "Save Daily Queue"}
          </button>
        </div>

        {queueQuery.data && (
          <div className="text-xs text-secondary flex flex-wrap items-center gap-4 pt-2 border-t border-white/5">
            <span>
              Queued clips ready:{" "}
              <strong className="text-text">{queueQuery.data.queued_clip_ids.length}</strong>
            </span>
            {queueQuery.data.next_run_at && (
              <span>
                Next scheduled post:{" "}
                <strong className="text-primary">
                  {new Date(queueQuery.data.next_run_at).toLocaleString()}
                </strong>
              </span>
            )}
          </div>
        )}
      </div>

      {/* Scheduled & History Timeline */}
      <div className="card rounded-3xl p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="font-semibold text-text flex items-center gap-2">
            <Calendar className="w-4 h-4 text-primary" /> Upload Timeline
          </h3>
          <div className="flex gap-1.5">
            {["all", "scheduled", "success", "failed"].map((st) => (
              <button
                key={st}
                onClick={() => setStatusFilter(st)}
                className={`px-3 py-1 rounded-lg text-xs font-medium transition-colors ${
                  statusFilter === st
                    ? "bg-primary text-white"
                    : "bg-white/5 text-secondary hover:text-white"
                }`}
              >
                {st.charAt(0).toUpperCase() + st.slice(1)}
              </button>
            ))}
          </div>
        </div>

        {uploadsQuery.isLoading ? (
          <div className="h-32 bg-white/5 rounded-2xl animate-pulse" />
        ) : Object.keys(grouped).length === 0 ? (
          <div className="py-10 text-center text-secondary text-sm">
            No scheduled or uploaded items matching this filter.
          </div>
        ) : (
          <div className="space-y-6">
            {Object.entries(grouped).map(([day, items]) => (
              <div key={day} className="space-y-3">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-secondary border-b border-white/5 pb-2">
                  {day}
                </h4>
                <div className="space-y-2.5">
                  {items.map((rec) => {
                    const clip = clipsMap.get(rec.clip_id);
                    return (
                      <div
                        key={rec.id}
                        className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3.5 rounded-2xl bg-white/5 border border-white/5"
                      >
                        <div className="min-w-0">
                          <Link
                            to={`/clips/${rec.clip_id}`}
                            className="font-medium text-sm text-text hover:text-primary truncate block"
                          >
                            {clip?.title || `Clip #${rec.clip_id}`}
                          </Link>
                          <p className="text-xs text-secondary">
                            {rec.scheduled_at
                              ? `Scheduled for ${new Date(rec.scheduled_at).toLocaleString()}`
                              : `Created ${new Date(rec.created_at).toLocaleString()}`}
                          </p>
                          {rec.error_message && (
                            <p className="text-xs text-red-400 mt-1">{rec.error_message}</p>
                          )}
                        </div>

                        <div className="flex items-center gap-3 shrink-0">
                          <span
                            className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium ${
                              rec.status === "success"
                                ? "bg-emerald-500/10 text-emerald-400 border border-emerald-400/20"
                                : rec.status === "failed"
                                  ? "bg-red-500/10 text-red-400 border border-red-500/20"
                                  : "bg-blue-500/10 text-blue-400 border border-blue-400/20"
                            }`}
                          >
                            {rec.status === "success" && <CheckCircle className="w-3 h-3" />}
                            {rec.status === "failed" && <AlertCircle className="w-3 h-3" />}
                            {rec.status}
                          </span>

                          {rec.youtube_url && (
                            <a
                              href={rec.youtube_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-xs text-primary hover:underline flex items-center gap-1"
                            >
                              Watch <ExternalLink className="w-3 h-3" />
                            </a>
                          )}

                          {(rec.status === "scheduled" || rec.status === "pending") && (
                            <button
                              onClick={() => cancelMutation.mutate(rec.id)}
                              className="p-1.5 rounded-lg text-secondary hover:text-red-400 hover:bg-red-500/10"
                              title="Cancel scheduled upload"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
