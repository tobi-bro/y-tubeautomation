import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { AlertCircle } from "lucide-react";
import { login } from "@/lib/api";
import { errorToString } from "@/lib/error";
import { useToast } from "@/hooks/useToast";

export function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();
  const location = useLocation();
  const { toast } = useToast();

  const from = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname || "/dashboard";

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login(email, password);
      toast({ title: "Welcome back", type: "success" });
      navigate(from, { replace: true });
    } catch (err) {
      setError(errorToString(err));
      toast({ title: "Login failed", description: errorToString(err), type: "error" });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-bg px-4">
      <div className="w-full max-w-md">
        <div className="flex items-center gap-2 mb-8">
          <div className="w-10 h-10 rounded-lg bg-primary flex items-center justify-center font-bold text-xs tracking-wider text-white">
            TOBI
          </div>
          <span className="font-bold text-xl tracking-tight text-text">TOBI SHORTS STUDIO</span>
        </div>

        <div className="card rounded-3xl p-8 shadow-2xl">
          <h2 className="text-2xl font-bold text-text mb-2">Sign in</h2>
          <p className="text-secondary mb-6">Connect your channel and start automating Shorts.</p>

          {error && (
            <div className="mb-4 p-3 rounded-xl bg-red-500/10 border border-red-500/20 flex items-start gap-2 text-sm text-red-400">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-2">
              <label className="text-sm font-medium text-secondary">Email address</label>
              <input
                type="email"
                className="input"
                placeholder="you@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>
            <div className="space-y-2">
              <label className="text-sm font-medium text-secondary">Password</label>
              <input
                type="password"
                className="input"
                placeholder="••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className={`btn-primary w-full py-3 ${loading ? "opacity-70 cursor-not-allowed" : ""}`}
            >
              {loading ? "Signing in..." : "Sign in"}
            </button>
          </form>

          <div className="mt-6 pt-6 border-t border-white/10">
            <p className="text-sm text-secondary mb-2">New to TOBI SHORTS STUDIO?</p>
            <Link
              to="/register"
              className="text-primary hover:text-red-500 text-sm font-medium underline"
            >
              Create an account
            </Link>
          </div>

          <div className="mt-6 p-4 rounded-xl bg-white/5 border border-white/5 text-xs text-secondary text-center">
            <p className="mb-1">Demo credentials:</p>
            <p className="font-mono text-text">demo@tobishorts.studio / demo1234</p>
          </div>
        </div>

        <p className="mt-8 text-xs text-secondary text-center">
          Long Videos. Endless Shorts. Fully Automated.
        </p>
      </div>
    </div>
  );
}
