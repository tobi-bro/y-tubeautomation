import { useState } from "react";
import { Calendar, X } from "lucide-react";

interface ScheduleModalProps {
  open: boolean;
  clipCount: number;
  defaultPrivacy?: "private" | "unlisted" | "public";
  submitting?: boolean;
  onClose: () => void;
  onConfirm: (scheduledAtIso: string, privacy: "private" | "unlisted" | "public") => void;
}

function defaultDateTimeLocal(): string {
  const d = new Date(Date.now() + 60 * 60 * 1000);
  d.setMinutes(0, 0, 0);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function ScheduleModal({
  open,
  clipCount,
  defaultPrivacy = "private",
  submitting = false,
  onClose,
  onConfirm,
}: ScheduleModalProps) {
  const [dateTime, setDateTime] = useState(defaultDateTimeLocal);
  const [privacy, setPrivacy] = useState<"private" | "unlisted" | "public">(defaultPrivacy);

  if (!open) return null;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!dateTime) return;
    onConfirm(new Date(dateTime).toISOString(), privacy);
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="card rounded-3xl max-w-md w-full p-6 bg-card border border-white/10 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2.5">
            <Calendar className="w-5 h-5 text-primary" />
            <h3 className="font-bold text-text text-lg">Schedule YouTube Upload</h3>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-secondary hover:text-white hover:bg-white/10"
            aria-label="Close"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <p className="text-sm text-secondary mb-5">
          Schedule {clipCount} selected {clipCount === 1 ? "clip" : "clips"} to publish automatically to your connected YouTube channel.
        </p>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <label className="text-xs font-medium text-secondary">Publish date &amp; time</label>
            <input
              type="datetime-local"
              value={dateTime}
              onChange={(e) => setDateTime(e.target.value)}
              className="input text-sm"
              required
            />
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-medium text-secondary">Privacy status</label>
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

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-xl bg-white/5 hover:bg-white/10 text-secondary text-sm"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="btn-primary py-2 px-5 text-sm"
            >
              {submitting ? "Scheduling…" : "Confirm Schedule"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
