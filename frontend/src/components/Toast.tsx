import { AlertCircle, CheckCircle, Info, AlertTriangle } from "lucide-react";
import { type Toast } from "@/hooks/useToast";

type ToastType = Toast["type"];

const ICONS: Record<ToastType, React.ElementType> = {
  success: CheckCircle,
  error: AlertCircle,
  warning: AlertTriangle,
  info: Info,
};

const COLORS: Record<ToastType, string> = {
  success: "text-emerald-400 border-emerald-400/20",
  error: "text-red-400 border-red-400/20",
  warning: "text-amber-400 border-amber-400/20",
  info: "text-blue-400 border-blue-400/20",
};

export function ToastItem({ toast: t, onDismiss }: { toast: Toast; onDismiss: (id: string) => void }) {
  const Icon = ICONS[t.type];
  const color = COLORS[t.type];
  return (
    <div
      className={`glass rounded-xl p-4 flex items-start gap-3 animate-fade-in border ${color}`}
      role="alert"
    >
      <Icon className="w-5 h-5 shrink-0 mt-0.5" />
      <div className="flex-1">
        <h4 className="font-semibold text-text">{t.title}</h4>
        {t.description && (
          <p className="text-sm text-secondary mt-1">{t.description}</p>
        )}
      </div>
      <button
        onClick={() => onDismiss(t.id)}
        className="text-white/40 hover:text-white transition-colors"
        aria-label="Dismiss"
      >
        ×
      </button>
    </div>
  );
}

export function ToastContainer({ toasts, dismiss }: { toasts: Toast[]; dismiss: (id: string) => void }) {
  return (
    <div className="fixed top-4 right-4 z-50 flex flex-col gap-2 pointer-events-none">
      {toasts.map((t) => (
        <ToastItem key={t.id} toast={t} onDismiss={dismiss} />
      ))}
    </div>
  );
}
