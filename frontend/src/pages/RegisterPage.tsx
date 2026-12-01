import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlertCircle } from "lucide-react";
import { register } from "@/lib/api";
import { errorToString } from "@/lib/error";
import { useToast } from "@/hooks/useToast";

export function RegisterPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();
  const { toast } = useToast();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await register(email, password, name || undefined);
      toast({ title: "Account created", type: "success" });
      navigate("/login", { replace: true });
    } catch (err: any) {
      setError(errorToString(err));
      toast({ title: "Registration failed", type: "error" });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-bg px-4">
      <div className="w-full max-w-md">
        <div className="flex items-center gap-2 mb-8">
          <div className="w-10 h-10 rounded-lg bg-primary flex items-center justify-center font-bold text-xs tracking-wider">
            TOBI
          </div>
          <span className="font-bold text-xl tracking-tight text-text">TOBI SHORTS STUDIO</span>
        </div>

        <div className="card rounded-3xl p-8 shadow-2xl">
          <h2 className="text-2xl font-bold text-text mb-2">Create account</h2>
          <p className="text-secondary mb-6">Start automating your YouTube Shorts.</p>

          {error && (
            <div className="mb-4 p-3 rounded-xl bg-red-500/10 border border-red-500/20 flex items-start gap-2 text-sm text-red-400">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-2">
              <label className="text-sm font-medium text-secondary">Full name</label>
              <input
                type="text"
                className="input"
                placeholder="Your name"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </div>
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
              {loading ? "Creating..." : "Create account"}
            </button>
          </form>

          <p className="mt-8 text-center text-xs text-secondary">
            Already have an account?{" "}
            <Link to="/login" className="text-primary hover:text-red-500 font-medium underline">
              Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
