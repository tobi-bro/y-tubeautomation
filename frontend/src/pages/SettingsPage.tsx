import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ShieldCheck,
  Link2,
  Key,
  Copy,
  Check,
  LogOut,
  Type,
  Sliders,
} from "lucide-react";
import {
  getChannel,
  getYouTubeAuthUrl,
  disconnectYouTube,
  getSettings,
  updateSettings,
  type Settings,
} from "@/lib/api";
import { errorToString } from "@/lib/error";
import { useToast } from "@/hooks/useToast";

export function SettingsPage() {
  const [searchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const [form, setForm] = useState<Settings>({
    default_clip_duration_seconds: 90,
    clip_mode: "fixed",
    output_width: 1080,
    output_height: 1920,
    default_privacy_status: "private",
    auto_upload: false,
    default_hashtags: "#shorts #gaming #shortsvideo",
    upload_interval_seconds: 60,
    max_concurrent_jobs: 2,
    caption_font: "Arial",
    caption_font_size: 48,
    caption_color: "white",
    caption_position: "center",
    google_client_id: "",
    google_client_secret: "",
    google_configured: false,
    google_redirect_uris: [
      "http://localhost:8000/api/auth/youtube/callback",
      "http://localhost:8000/api/youtube/callback",
    ],
  });
  const [clientIdInput, setClientIdInput] = useState("");
  const [clientSecretInput, setClientSecretInput] = useState("");
  const [copiedUri, setCopiedUri] = useState<string | null>(null);
  const [connecting, setConnecting] = useState(false);

  const channelQuery = useQuery({ queryKey: ["youtube-channel"], queryFn: getChannel });
  const settingsQuery = useQuery({ queryKey: ["settings"], queryFn: getSettings });

  useEffect(() => {
    const ytStatus = searchParams.get("youtube");
    const errorParam = searchParams.get("error");
    if (ytStatus === "connected") {
      toast({
        title: "YouTube Channel Connected!",
        description: "Your channel is now authorized for Shorts uploads.",
        type: "success",
      });
      queryClient.invalidateQueries({ queryKey: ["youtube-channel"] });
    } else if (errorParam) {
      toast({
        title: "YouTube Connection Failed",
        description: errorParam.replace(/_/g, " "),
        type: "error",
      });
    }
  }, [searchParams, toast, queryClient]);

  useEffect(() => {
    if (!settingsQuery.data) return;
    setForm(settingsQuery.data);
    setClientIdInput(settingsQuery.data.google_client_id || "");
  }, [settingsQuery.data]);

  const updateMutation = useMutation({
    mutationFn: updateSettings,
    onSuccess: (updated) => {
      queryClient.setQueryData(["settings"], updated);
      setClientSecretInput("");
      toast({ title: "Settings saved!", type: "success" });
    },
    onError: (err) => toast({ title: "Save failed", description: errorToString(err), type: "error" }),
  });

  const disconnectMutation = useMutation({
    mutationFn: disconnectYouTube,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["youtube-channel"] });
      toast({ title: "Channel disconnected", type: "info" });
    },
    onError: (err) => toast({ title: "Disconnect failed", description: errorToString(err), type: "error" }),
  });

  async function connectYouTube() {
    setConnecting(true);
    try {
      const { auth_url } = await getYouTubeAuthUrl();
      window.location.href = auth_url;
    } catch (err) {
      setConnecting(false);
      toast({ title: "Connection failed", description: errorToString(err), type: "error" });
    }
  }

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedUri(text);
    setTimeout(() => setCopiedUri(null), 2000);
    toast({ title: "Copied to clipboard", description: text, type: "info" });
  };

  if (settingsQuery.isLoading) {
    return (
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 animate-pulse">
        <div className="card h-96" />
        <div className="lg:col-span-2 card h-96" />
      </div>
    );
  }

  const channel = channelQuery.data;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-text">Studio Settings</h1>
        <p className="text-secondary">
          Configure Google OAuth, YouTube connection, animated caption style, and pipeline defaults.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column: YouTube Channel & OAuth */}
        <div className="lg:col-span-1 space-y-6">
          <div className="card rounded-3xl p-6 space-y-5">
            <div className="flex items-center gap-3">
              <ShieldCheck className="w-5 h-5 text-primary shrink-0" />
              <h3 className="font-semibold text-text">YouTube Channel</h3>
            </div>

            {channel?.connected ? (
              <div className="space-y-4">
                <div className="flex items-center gap-3.5 p-3.5 rounded-2xl bg-emerald-500/10 border border-emerald-400/20">
                  {channel.channel_thumbnail && (
                    <img
                      src={channel.channel_thumbnail}
                      alt={channel.channel_title || "Channel"}
                      className="w-11 h-11 rounded-full object-cover"
                    />
                  )}
                  <div className="min-w-0">
                    <p className="font-semibold text-text truncate">{channel.channel_title}</p>
                    <p className="text-xs text-emerald-400">
                      {channel.subscriber_count ? `${channel.subscriber_count} subscribers` : "Authorized"}
                    </p>
                  </div>
                </div>
                <button
                  onClick={() => disconnectMutation.mutate()}
                  disabled={disconnectMutation.isPending}
                  className="w-full py-2.5 rounded-xl bg-red-500/10 hover:bg-red-500/20 text-red-400 border border-red-500/20 text-sm font-medium flex items-center justify-center gap-2"
                >
                  <LogOut className="w-4 h-4" /> Disconnect Channel
                </button>
              </div>
            ) : (
              <div className="space-y-3">
                <p className="text-sm text-secondary">
                  Authorize your channel via Google OAuth 2.0 to upload &amp; schedule Shorts.
                </p>
                <button
                  onClick={connectYouTube}
                  disabled={connecting || !form.google_configured}
                  className={`btn-primary w-full py-3 flex items-center justify-center gap-2 ${!form.google_configured ? "opacity-50 cursor-not-allowed" : ""
                    }`}
                >
                  <Link2 className="w-4 h-4" />
                  {connecting ? "Redirecting to Google…" : "Connect YouTube Channel"}
                </button>
                {!form.google_configured && (
                  <p className="text-xs text-amber-400">
                    Save your Google Client ID &amp; Secret below first.
                  </p>
                )}
              </div>
            )}
          </div>

          <div className="card rounded-3xl p-6 space-y-4">
            <div className="flex items-center gap-2.5">
              <Key className="w-4 h-4 text-primary" />
              <h3 className="font-semibold text-text text-sm">Google OAuth Credentials</h3>
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                updateMutation.mutate({
                  google_client_id: clientIdInput.trim(),
                  ...(clientSecretInput.trim()
                    ? { google_client_secret: clientSecretInput.trim() }
                    : {}),
                });
              }}
              className="space-y-3"
            >
              <div className="space-y-1">
                <label className="text-xs text-secondary">Client ID</label>
                <input
                  type="text"
                  value={clientIdInput}
                  onChange={(e) => setClientIdInput(e.target.value)}
                  className="input text-xs"
                  placeholder="xxxxx.apps.googleusercontent.com"
                />
              </div>
              <div className="space-y-1">
                <label className="text-xs text-secondary">Client Secret</label>
                <input
                  type="password"
                  value={clientSecretInput}
                  onChange={(e) => setClientSecretInput(e.target.value)}
                  className="input text-xs"
                  placeholder={form.google_configured ? "•••••••• (saved)" : "Enter client secret"}
                />
              </div>
              <button
                type="submit"
                disabled={updateMutation.isPending}
                className="btn-primary w-full py-2 text-xs font-medium"
              >
                Save Credentials
              </button>
            </form>

            <div className="pt-3 border-t border-white/5 space-y-2">
              <p className="text-[11px] text-secondary">Authorized Redirect URIs:</p>
              {form.google_redirect_uris.map((uri) => (
                <div
                  key={uri}
                  className="flex items-center justify-between gap-2 p-2 rounded-lg bg-white/5 text-[11px] font-mono text-secondary"
                >
                  <span className="truncate">{uri}</span>
                  <button
                    type="button"
                    onClick={() => copyToClipboard(uri)}
                    className="text-white/60 hover:text-white shrink-0"
                    title="Copy URI"
                  >
                    {copiedUri === uri ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Right Column: Caption Style & Processing Defaults */}
        <div className="lg:col-span-2 space-y-6">
          {/* Caption Style Studio */}
          <div className="card rounded-3xl p-6 space-y-5">
            <div className="flex items-center gap-2.5">
              <Type className="w-5 h-5 text-primary" />
              <h3 className="font-semibold text-text">Caption Style</h3>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-12 gap-6 items-center">
              <div className="md:col-span-7 space-y-4">
                <div className="grid grid-cols-2 gap-4">
                  <div className="space-y-1.5">
                    <label className="text-xs text-secondary">Font Family</label>
                    <select
                      value={form.caption_font}
                      onChange={(e) => setForm({ ...form, caption_font: e.target.value })}
                      className="input text-sm"
                    >
                      <option value="Arial">Arial Bold</option>
                      <option value="Impact">Impact</option>
                      <option value="Montserrat">Montserrat</option>
                      <option value="Roboto">Roboto</option>
                    </select>
                  </div>
                  <div className="space-y-1.5">
                    <label className="text-xs text-secondary">Font Size ({form.caption_font_size}px)</label>
                    <input
                      type="range"
                      min={28}
                      max={72}
                      value={form.caption_font_size}
                      onChange={(e) => setForm({ ...form, caption_font_size: Number(e.target.value) })}
                      className="w-full accent-primary mt-2"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-4">
                  <div className="space-y-1.5">
                    <label className="text-xs text-secondary">Caption Color</label>
                    <select
                      value={form.caption_color}
                      onChange={(e) => setForm({ ...form, caption_color: e.target.value })}
                      className="input text-sm"
                    >
                      <option value="white">White</option>
                      <option value="yellow">Yellow</option>
                      <option value="red">Crimson Red</option>
                      <option value="cyan">Cyan</option>
                    </select>
                  </div>
                  <div className="space-y-1.5">
                    <label className="text-xs text-secondary">Vertical Position</label>
                    <select
                      value={form.caption_position}
                      onChange={(e) =>
                        setForm({ ...form, caption_position: e.target.value as "top" | "center" | "bottom" })
                      }
                      className="input text-sm"
                    >
                      <option value="top">Top</option>
                      <option value="center">Center</option>
                      <option value="bottom">Bottom</option>
                    </select>
                  </div>
                </div>
              </div>

              {/* Live 9:16 Preview Box */}
              <div className="md:col-span-5">
                <div className="aspect-[9/16] max-h-56 mx-auto bg-gradient-to-b from-zinc-800 to-zinc-950 rounded-2xl border border-white/10 relative overflow-hidden flex px-3 py-4">
                  <div
                    className={`w-full text-center font-extrabold drop-shadow-[0_2px_4px_rgba(0,0,0,0.9)] ${form.caption_position === "top"
                      ? "self-start"
                      : form.caption_position === "bottom"
                        ? "self-end"
                        : "self-center"
                      }`}
                    style={{
                      fontFamily: form.caption_font,
                      fontSize: `${Math.round(form.caption_font_size * 0.36)}px`,
                      color: form.caption_color,
                    }}
                  >
                    WORD BY <span className="text-primary">WORD</span> CAPTIONS
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Processing & Upload Defaults */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              updateMutation.mutate({
                clip_mode: form.clip_mode,
                default_clip_duration_seconds: form.default_clip_duration_seconds,
                default_privacy_status: form.default_privacy_status,
                auto_upload: form.auto_upload,
                default_hashtags: form.default_hashtags,
                upload_interval_seconds: form.upload_interval_seconds,
                max_concurrent_jobs: form.max_concurrent_jobs,
                caption_font: form.caption_font,
                caption_font_size: form.caption_font_size,
                caption_color: form.caption_color,
                caption_position: form.caption_position,
              });
            }}
            className="card rounded-3xl p-6 space-y-5"
          >
            <div className="flex items-center gap-2.5">
              <Sliders className="w-5 h-5 text-primary" />
              <h3 className="font-semibold text-text">Pipeline &amp; Upload Defaults</h3>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <label className="text-xs text-secondary">Default Clip Mode</label>
                <select
                  value={form.clip_mode}
                  onChange={(e) => setForm({ ...form, clip_mode: e.target.value as "fixed" | "smart" })}
                  className="input text-sm"
                >
                  <option value="smart">Smart AI Highlights</option>
                  <option value="fixed">Fixed Consecutive</option>
                </select>
              </div>
              <div className="space-y-1.5">
                <label className="text-xs text-secondary">Default Clip Duration (sec)</label>
                <input
                  type="number"
                  min={15}
                  max={180}
                  value={form.default_clip_duration_seconds}
                  onChange={(e) => setForm({ ...form, default_clip_duration_seconds: Number(e.target.value) })}
                  className="input text-sm"
                />
              </div>
              <div className="space-y-1.5">
                <label className="text-xs text-secondary">Default YouTube Privacy</label>
                <select
                  value={form.default_privacy_status}
                  onChange={(e) =>
                    setForm({ ...form, default_privacy_status: e.target.value as "private" | "unlisted" | "public" })
                  }
                  className="input text-sm"
                >
                  <option value="private">Private</option>
                  <option value="unlisted">Unlisted</option>
                  <option value="public">Public</option>
                </select>
              </div>
              <div className="space-y-1.5">
                <label className="text-xs text-secondary">Max Concurrent Jobs</label>
                <input
                  type="number"
                  min={1}
                  max={4}
                  value={form.max_concurrent_jobs}
                  onChange={(e) => setForm({ ...form, max_concurrent_jobs: Number(e.target.value) })}
                  className="input text-sm"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <label className="text-xs text-secondary">Default Hashtags</label>
              <input
                type="text"
                value={form.default_hashtags}
                onChange={(e) => setForm({ ...form, default_hashtags: e.target.value })}
                className="input text-sm font-mono"
              />
            </div>

            <label className="flex items-center gap-2.5 text-sm text-text cursor-pointer select-none">
              <input
                type="checkbox"
                checked={form.auto_upload}
                onChange={(e) => setForm({ ...form, auto_upload: e.target.checked })}
                className="w-4 h-4 rounded border-white/20 bg-white/5 text-primary focus:ring-primary"
              />
              <span>Automatically upload generated clips when channel is connected</span>
            </label>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={updateMutation.isPending}
                className="btn-primary py-3 px-6 text-sm font-semibold"
              >
                {updateMutation.isPending ? "Saving…" : "Save All Settings"}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
