import { useState, useEffect } from "react";
import { BrowserRouter, Routes, Route, Navigate, useLocation, Outlet } from "react-router-dom";
import { Layout } from "@/components/Layout";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { ToastProvider } from "@/hooks/useToast";
import { LoginPage } from "@/pages/LoginPage";
import { RegisterPage } from "@/pages/RegisterPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { NewProjectPage } from "@/pages/NewProjectPage";
import { ProjectDetailPage } from "@/pages/ProjectDetailPage";
import { ClipEditorPage } from "@/pages/ClipEditorPage";
import { ClipsPage } from "@/pages/ClipsPage";
import { ScheduleCalendarPage } from "@/pages/ScheduleCalendarPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { isAuthenticated, getMe } from "@/lib/api";

function ProtectedRoute() {
  const [ready, setReady] = useState(() => isAuthenticated());
  const [authed, setAuthed] = useState(() => isAuthenticated());
  const location = useLocation();

  useEffect(() => {
    let cancelled = false;
    if (!isAuthenticated()) {
      setAuthed(false);
      setReady(true);
      return;
    }

    (async () => {
      try {
        await getMe();
        if (!cancelled) {
          setAuthed(true);
          setReady(true);
        }
      } catch {
        if (!cancelled) {
          setAuthed(false);
          setReady(true);
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [location.pathname]);

  if (!ready && !authed) {
    return (
      <div className="min-h-screen bg-bg flex items-center justify-center p-6">
        <div className="flex flex-col items-center gap-3">
          <div className="w-10 h-10 rounded-full border-4 border-primary/30 border-t-primary animate-[spin_1s_linear_infinite]" />
          <p className="text-secondary text-sm">Verifying session…</p>
        </div>
      </div>
    );
  }

  if (!authed) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  return <Outlet />;
}

export default function App() {
  return (
    <ErrorBoundary>
      <ToastProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route element={<Layout />}>
              <Route index element={<Navigate to="/dashboard" replace />} />
              <Route element={<ProtectedRoute />}>
                <Route path="dashboard" element={<DashboardPage />} />
                <Route path="projects/new" element={<NewProjectPage />} />
                <Route path="import" element={<NewProjectPage />} />
                <Route path="projects/:id" element={<ProjectDetailPage />} />
                <Route path="clips" element={<ClipsPage />} />
                <Route path="shorts" element={<ClipsPage />} />
                <Route path="clips/:id" element={<ClipEditorPage />} />
                <Route path="schedule" element={<ScheduleCalendarPage />} />
                <Route path="settings" element={<SettingsPage />} />
              </Route>
            </Route>
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Routes>
        </BrowserRouter>
      </ToastProvider>
    </ErrorBoundary>
  );
}
