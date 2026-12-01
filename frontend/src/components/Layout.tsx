import { Outlet } from "react-router-dom";
import { Navbar } from "./Navbar";
import { ToastContainer } from "./Toast";
import { useToast } from "@/hooks/useToast";

export function Layout() {
  const { toasts, dismiss } = useToast();

  return (
    <div className="min-h-screen relative">
      <Navbar />
      <main className="pt-16 pb-12 px-4 lg:px-8 max-w-7xl mx-auto">
        <Outlet />
      </main>
      <ToastContainer toasts={toasts} dismiss={dismiss} />
    </div>
  );
}
