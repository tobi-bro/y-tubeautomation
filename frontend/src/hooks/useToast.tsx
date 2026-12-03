/* eslint-disable react-refresh/only-export-components */
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { ToastContainer } from "@/components/Toast";

export type Toast = {
  id: string;
  title: string;
  description?: string;
  type: "success" | "error" | "info" | "warning";
};

type ToastInput = {
  title: string;
  description?: string;
  type?: Toast["type"];
};

interface ToastContextValue {
  toasts: Toast[];
  toast: (input: ToastInput) => string;
  dismiss: (id: string) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);

  const dismiss = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const toast = useCallback(({ title, description, type = "info" }: ToastInput) => {
    const id = Math.random().toString(36).slice(2, 9);
    setToasts((prev) => [...prev, { id, title, description, type }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 5000);
    return id;
  }, []);

  return (
    <ToastContext.Provider value={{ toasts, toast, dismiss }}>
      {children}
      <ToastContainer toasts={toasts} dismiss={dismiss} />
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  const [fallbackToasts, setFallbackToasts] = useState<Toast[]>([]);

  const fallbackToast = useCallback(({ title, description, type = "info" }: ToastInput) => {
    const id = Math.random().toString(36).slice(2, 9);
    setFallbackToasts((prev) => [...prev, { id, title, description, type }]);
    setTimeout(() => setFallbackToasts((prev) => prev.filter((t) => t.id !== id)), 5000);
    return id;
  }, []);

  const fallbackDismiss = useCallback((id: string) => {
    setFallbackToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  if (ctx) return ctx;
  return { toasts: fallbackToasts, toast: fallbackToast, dismiss: fallbackDismiss };
}
