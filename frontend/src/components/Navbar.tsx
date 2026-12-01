import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  LayoutDashboard,
  Upload,
  PlayCircle,
  LogOut,
  ShieldCheck,
  Menu,
  X,
} from "lucide-react";
import { useToast } from "@/hooks/useToast";

export function Navbar() {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const { toast } = useToast();

  const handleLogout = () => {
    localStorage.removeItem("tobi_token");
    navigate("/login");
    toast({ title: "Logged out", type: "success" });
  };

  const isActive = (path: string) => location.pathname === path;

  return (
    <>
      <nav className="fixed top-0 left-0 right-0 h-16 bg-card border-b border-white/5 z-40">
        <div className="flex items-center justify-between px-6 h-full">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-primary flex items-center justify-center font-bold text-xs tracking-wider">
              TOBI
            </div>
            <span className="font-bold text-xl tracking-tight text-text">TOBI SHORTS STUDIO</span>
          </div>

          <div className="hidden md:flex items-center gap-6">
            <NavLink to="/dashboard" icon={LayoutDashboard} label="Dashboard" active={isActive("/dashboard")} />
            <NavLink to="/import" icon={Upload} label="Import" active={isActive("/import")} />
            <NavLink to="/shorts" icon={PlayCircle} label="Shorts" active={isActive("/shorts")} />
            <NavLink to="/settings" icon={ShieldCheck} label="Settings" active={isActive("/settings")} />
            <button
              onClick={handleLogout}
              className="flex items-center gap-2 text-secondary hover:text-red-400 transition-colors"
            >
              <LogOut className="w-4 h-4" /> Sign out
            </button>
          </div>

          <button
            className="md:hidden p-1.5 text-secondary hover:text-primary"
            onClick={() => setOpen((o) => !o)}
            aria-label="Open menu"
          >
            <Menu className="w-5 h-5" />
          </button>
        </div>
      </nav>

      {open && (
        <div
          className="fixed inset-0 z-50 flex"
          onClick={() => setOpen(false)}
          aria-hidden="true"
        >
          <div className="flex flex-col w-72 bg-card border-r border-white/5 shadow-2xl" onClick={(e) => e.stopPropagation()}>
            <div className="px-6 py-4 border-b border-white/5 flex items-center justify-between">
              <span className="font-bold text-text">Menu</span>
              <button
                className="text-white/40 hover:text-white"
                onClick={() => setOpen(false)}
                aria-label="Close menu"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="py-2">
              <MobileLink to="/dashboard" icon={LayoutDashboard} label="Dashboard" active={isActive("/dashboard")} />
              <MobileLink to="/import" icon={Upload} label="Import" active={isActive("/import")} />
              <MobileLink to="/shorts" icon={PlayCircle} label="Shorts" active={isActive("/shorts")} />
              <MobileLink to="/settings" icon={ShieldCheck} label="Settings" active={isActive("/settings")} />
              <div className="pt-4 px-6 border-t border-white/10">
                <button
                  onClick={handleLogout}
                  className="w-full text-left flex items-center gap-2 text-secondary hover:text-red-400 transition-colors px-4 py-2"
                >
                  <LogOut className="w-4 h-4" /> Sign out
                </button>
              </div>
            </div>
          </div>
          <div className="flex-1 bg-black/40 backdrop-blur" />
        </div>
      )}
    </>
  );
}

function NavLink({ to, icon: Icon, label, active }: { to: string; icon: React.ElementType; label: string; active: boolean }) {
  return (
    <Link
      to={to}
      className={`flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
        active ? "bg-primary/10 text-primary border border-primary/20" : "text-secondary hover:text-text hover:bg-white/5"
      }`}
    >
      <Icon className="w-4 h-4" />
      {label}
    </Link>
  );
}

function MobileLink({ to, icon: Icon, label, active }: { to: string; icon: React.ElementType; label: string; active: boolean }) {
  return (
    <Link
      to={to}
      className={`flex items-center gap-3 px-6 py-3 text-sm font-medium transition-colors ${
        active ? "text-primary bg-primary/5" : "text-secondary hover:text-text"
      }`}
    >
      <Icon className="w-5 h-5 shrink-0" />
      {label}
    </Link>
  );
}
