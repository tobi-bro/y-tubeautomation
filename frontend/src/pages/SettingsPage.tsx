import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  ShieldCheck,
  Link2,
  Key,
  Copy,
  Check,
  ExternalLink,
  LogOut,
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
  const [channel, setChannel] = useState<{
    connected: boolean;
    channel_title: string | null;
    channel_thumbnail: string | null;
  } | null>(null);
  const [settings, setSettings] = useState<Settings>({
    default_clip_duration_seconds: 90,
    output_width: 1080,
    output_height: 1920,
    default_privacy_status: "private",
    auto_upload: false,
    default_hashtags: "#shorts #gaming #shortsvideo",
    upload_interval_seconds: 60,
    max_concurrent_jobs: 2,
    google_client_id: "",
    google_client_secret: "",
    google_configured: false,
    google_redirect_uris: [
      "http://localhost:8000/api/upload/youtube/callback",
      "http://localhost:8000/api/auth/youtube/callback",
    ],
  });
  const [clientIdInput, setClientIdInput] = useState("");
  const [clientSecretInput, setClientSecretInput] = useState("");
  const [copiedUri, setCopiedUri] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const { toast } = useToast();

  useEffect(() => {
    // Check if redirected from OAuth callback
    const ytStatus = searchParams.get("youtube");
    const errorParam = searchParams.get("error");
    if (ytStatus === "connected") {
      toast({
        title: "YouTube Channel Connected!",
        description: "Your channel is now authorized for Shorts uploads.",
        type: "success",
      });
    } else if (errorParam) {
      toast({
        title: "YouTube Connection Failed",
        description: errorParam.replace(/_/g, " "),
        type: "error",
      });
    }
    loadData();
  }, [searchParams]);

  async function loadData() {
    try {
      const [ch, st] = await Promise.all([
        getChannel().catch(() => ({ connected: false, channel_title: null, channel_thumbnail: null })),
        getSettings().catch(() => null),
      ]);
      setChannel(ch);
      if (st) {
        setSettings(st);
        setClientIdInput(st.google_client_id || "");
      }
    } catch {}
    setLoading(false);
  }

  async function connectYouTube() {
    setConnecting(true);
    try {
      const { auth_url } = await getYouTubeAuthUrl();
      window.location.href = auth_url;
    } catch (err: any) {
      setConnecting(false);
      const detail = errorToString(err);
      toast({ title: "Connection failed", description: detail, type: "error" });
    }
  }

  async function handleDisconnect() {
    if (!window.confirm("Disconnect your YouTube channel? Automatic uploads will be disabled until reconnected.")) {
      return;
    }
    try {
      await disconnectYouTube();
      setChannel({ connected: false, channel_title: null, channel_thumbnail: null });
      toast({ title: "Channel disconnected", type: "info" });
    } catch {
      toast({ title: "Failed to disconnect", type: "error" });
    }
  }

  async function handleSaveCredentials(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const payload: Partial<Settings> = {
        google_client_id: clientIdInput.trim(),
      };
      if (clientSecretInput.trim()) {
        payload.google_client_secret = clientSecretInput.trim();
      }
      const updated = await updateSettings(payload);
      setSettings(updated);
      setClientSecretInput("");
      toast({ title: "Google OAuth credentials updated!", type: "success" });
    } catch (err: any) {
      toast({
        title: "Save failed",
        description: errorToString(err),
        type: "error",
      });
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveSettings(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const updated = await updateSettings({
        default_clip_duration_seconds: settings.default_clip_duration_seconds,
        default_privacy_status: settings.default_privacy_status,
        auto_upload: settings.auto_upload,
        default_hashtags: settings.default_hashtags,
        upload_interval_seconds: settings.upload_interval_seconds,
        max_concurrent_jobs: settings.max_concurrent_jobs,
      });
      setSettings(updated);
      toast({ title: "Preferences saved successfully", type: "success" });
    } catch (err: any) {
      toast({ title: "Save failed", description: errorToString(err), type: "error" });
    } finally {
      setSaving(false);
    }
  }

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedUri(text);
    setTimeout(() => setCopiedUri(null), 2000);
    toast({ title: "Copied to clipboard", description: text, type: "info" });
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <p className="text-secondary">Loading settings…</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-text">Studio Settings</h1>
        <p className="text-secondary">
          Configure Google OAuth, YouTube Data API upload credentials, and processing parameters.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column: YouTube Channel & OAuth Setup */}
        <div className="lg:col-span-1 space-y-6">
          {/* YouTube Connection Status Card */}
          <div className="card rounded-3xl p-6 border border-white/10">
            <div className="flex items-center gap-3 mb-5">
              <ShieldCheck className="w-5 h-5 text-primary shrink-0" />
              <h3 className="font-semibold text-text">YouTube Channel</h3>
            </div>

            {channel?.connected ? (
              <div className="space-y-4">
                <div className="flex items-center gap-3.5 p-3.5 rounded-2xl bg-emerald-500/10 border border-emerald-400/20">
                  {channel.channel_thumbnail ? (
                    <img
                      src={channel.channel_thumbnail}
                      alt="channel"
                      className="w-12 h-12 rounded-full border border-emerald-400/30 object-cover"
                    />
                  ) : (
                    <div className="w-12 h-12 rounded-full bg-emerald-500/20 flex items-center justify-center text-emerald-400 font-bold">
                      YT
                    </div>
                  )}
                  <div className="min-w-0 flex-1">
                    <p className="font-bold text-text text-sm truncate">{channel.channel_title}</p>
                    <p className="text-xs text-emerald-400 flex items-center gap-1 mt-0.5">
                      <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" /> Authorized & Ready
                    </p>
                  </div>
                </div>

                <p className="text-xs text-secondary leading-relaxed">
                  Generated Shorts will be uploaded to this channel according to your privacy and interval preferences.
                </p>

                <button
                  type="button"
                  onClick={handleDisconnect}
                  className="btn-ghost w-full py-2.5 text-xs text-red-400 hover:text-red-300 hover:bg-red-500/10 flex items-center justify-center gap-1.5"
                >
                  <LogOut className="w-3.5 h-3.5" /> Disconnect Channel
                </button>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="p-3.5 rounded-2xl bg-white/5 border border-white/10 text-xs text-secondary leading-relaxed">
                  Connect your YouTube channel to enable 1-click uploads and fully automated publishing of your 90-second vertical Shorts.
                </div>

                <button
                  type="button"
                  onClick={connectYouTube}
                  disabled={connecting}
                  className="btn-primary w-full py-3.5 text-sm font-bold flex items-center justify-center gap-2 shadow-lg shadow-primary/20"
                >
                  <Link2 className="w-4 h-4" />
                  {connecting ? "Opening Google OAuth…" : "Connect YouTube Channel"}
                </button>

                <p className="text-[11px] text-secondary/80 text-center">
                  Google passwords are never stored. OAuth tokens are encrypted at rest with AES-256 (Fernet).
                </p>
              </div>
            )}
          </div>

          {/* Google OAuth Credentials Configuration */}
          <div className="card rounded-3xl p-6 border border-white/10">
            <div className="flex items-center gap-2.5 mb-4">
              <Key className="w-4 h-4 text-primary shrink-0" />
              <h3 className="font-semibold text-text text-sm">Google Cloud OAuth Setup</h3>
            </div>

            <p className="text-xs text-secondary mb-4 leading-relaxed">
              To connect YouTube, provide your OAuth 2.0 Web Application credentials from{" "}
              <a
                href="https://console.cloud.google.com/apis/credentials"
                target="_blank"
                rel="noopener noreferrer"
                className="text-primary hover:underline inline-flex items-center gap-1"
              >
                Google Cloud Console <ExternalLink className="w-3 h-3" />
              </a>
            </p>

            <form onSubmit={handleSaveCredentials} className="space-y-3.5">
              <div>
                <label className="block text-xs font-medium text-secondary mb-1">
                  Google Client ID
                </label>
                <input
                  type="text"
                  className="input text-xs font-mono py-2"
                  placeholder="...apps.googleusercontent.com"
                  value={clientIdInput}
                  onChange={(e) => setClientIdInput(e.target.value)}
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-secondary mb-1">
                  Google Client Secret {settings.google_configured && "(Configured)"}
                </label>
                <input
                  type="password"
                  className="input text-xs font-mono py-2"
                  placeholder={settings.google_configured ? "••••••••••••••••••••••••" : "Enter client secret"}
                  value={clientSecretInput}
                  onChange={(e) => setClientSecretInput(e.target.value)}
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-secondary mb-1.5">
                  Authorized Redirect URIs (Add to Google Cloud)
                </label>
                <div className="space-y-1.5">
                  {(settings.google_redirect_uris || [
                    "http://localhost:8000/api/upload/youtube/callback",
                    "http://localhost:8000/api/auth/youtube/callback",
                  ]).map((uri) => (
                    <div
                      key={uri}
                      className="flex items-center justify-between p-2 rounded-xl bg-black/40 border border-white/10 text-xs font-mono text-secondary"
                    >
                      <span className="truncate mr-2">{uri}</span>
                      <button
                        type="button"
                        onClick={() => copyToClipboard(uri)}
                        className="text-primary hover:text-white p-1 shrink-0"
                        title="Copy URI"
                      >
                        {copiedUri === uri ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                      </button>
                    </div>
                  ))}
                </div>
              </div>

              <button
                type="submit"
                disabled={saving || !clientIdInput.trim()}
                className="btn-primary w-full py-2.5 text-xs font-semibold"
              >
                {saving ? "Saving…" : "Save OAuth Credentials"}
              </button>
            </form>
          </div>
        </div>

        {/* Right Column: Processing & Automation Preferences */}
        <div className="lg:col-span-2 space-y-6">
          <div className="card rounded-3xl p-6 sm:p-8 border border-white/10">
            <h3 className="font-bold text-text text-lg mb-6">Automation & Encoding Engine</h3>

            <form onSubmit={handleSaveSettings} className="space-y-6">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div>
                  <label className="block text-xs font-bold uppercase tracking-wider text-secondary mb-2">
                    Default Clip Duration (Seconds)
                  </label>
                  <input
                    type="number"
                    min="15"
                    max="180"
                    step="5"
                    className="input font-semibold"
                    value={settings.default_clip_duration_seconds}
                    onChange={(e) =>
                      setSettings({
                        ...settings,
                        default_clip_duration_seconds: Number(e.target.value) || 90,
                      })
                    }
                  />
                  <p className="text-xs text-secondary/70 mt-1.5">
                    Consecutive segments will be cut to this length (default: 90s). The final remainder is always preserved.
                  </p>
                </div>

                <div>
                  <label className="block text-xs font-bold uppercase tracking-wider text-secondary mb-2">
                    Default Privacy Status
                  </label>
                  <select
                    className="input font-semibold"
                    value={settings.default_privacy_status}
                    onChange={(e) =>
                      setSettings({ ...settings, default_privacy_status: e.target.value })
                    }
                  >
                    <option value="private">Private (Only you can view)</option>
                    <option value="unlisted">Unlisted (Anyone with link can view)</option>
                    <option value="public">Public (Published to everyone)</option>
                  </select>
                  <p className="text-xs text-secondary/70 mt-1.5">
                    Privacy status applied when uploading generated Shorts to YouTube.
                  </p>
                </div>

                <div className="md:col-span-2">
                  <label className="block text-xs font-bold uppercase tracking-wider text-secondary mb-2">
                    Default Tags & Hashtags
                  </label>
                  <input
                    type="text"
                    className="input"
                    placeholder="#shorts #gaming #shortsvideo"
                    value={settings.default_hashtags}
                    onChange={(e) =>
                      setSettings({ ...settings, default_hashtags: e.target.value })
                    }
                  />
                  <p className="text-xs text-secondary/70 mt-1.5">
                    Included in Shorts title, description, and YouTube Data API tags.
                  </p>
                </div>

                <div>
                  <label className="block text-xs font-bold uppercase tracking-wider text-secondary mb-2">
                    Upload Spacing Interval (Seconds)
                  </label>
                  <input
                    type="number"
                    min="0"
                    max="3600"
                    step="10"
                    className="input font-semibold"
                    value={settings.upload_interval_seconds}
                    onChange={(e) =>
                      setSettings({
                        ...settings,
                        upload_interval_seconds: Number(e.target.value) || 60,
                      })
                    }
                  />
                  <p className="text-xs text-secondary/70 mt-1.5">
                    Delay between consecutive uploads to prevent API bursts and spam flagging.
                  </p>
                </div>

                <div>
                  <label className="block text-xs font-bold uppercase tracking-wider text-secondary mb-2">
                    Max Concurrent Encoding Jobs
                  </label>
                  <input
                    type="number"
                    min="1"
                    max="4"
                    className="input font-semibold"
                    value={settings.max_concurrent_jobs}
                    onChange={(e) =>
                      setSettings({
                        ...settings,
                        max_concurrent_jobs: Number(e.target.value) || 2,
                      })
                    }
                  />
                  <p className="text-xs text-secondary/70 mt-1.5">
                    Optimized for 8GB RAM Windows systems (recommendation: 1 or 2).
                  </p>
                </div>

                <div className="md:col-span-2 p-4 rounded-2xl bg-white/5 border border-white/10 flex items-start gap-3">
                  <input
                    type="checkbox"
                    id="autoUploadCheckSetting"
                    checked={settings.auto_upload}
                    onChange={(e) =>
                      setSettings({ ...settings, auto_upload: e.target.checked })
                    }
                    className="w-5 h-5 mt-0.5 rounded text-primary bg-black/40 border-white/20 focus:ring-primary focus:ring-offset-0 cursor-pointer shrink-0"
                  />
                  <label htmlFor="autoUploadCheckSetting" className="cursor-pointer">
                    <p className="text-sm font-bold text-text">Enable Automatic YouTube Uploads</p>
                    <p className="text-xs text-secondary mt-0.5">
                      When enabled, newly generated Shorts are automatically queued and uploaded to your connected YouTube channel immediately after FFmpeg encoding completes.
                    </p>
                  </label>
                </div>
              </div>

              {/* Resolution & Format Specs Info */}
              <div className="p-4 rounded-2xl bg-black/30 border border-white/5 flex flex-wrap items-center justify-between gap-4 text-xs text-secondary">
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-text">Resolution:</span>
                  <span className="font-mono text-primary font-bold">1080x1920 (9:16 Vertical)</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-text">Aspect Method:</span>
                  <span>Fit with blurred background padding</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-text">Codecs:</span>
                  <span>H.264 (libx264) + AAC</span>
                </div>
              </div>

              <div className="pt-4 border-t border-white/10 flex items-center justify-end">
                <button
                  type="submit"
                  disabled={saving}
                  className="btn-primary px-8 py-3 text-sm font-bold shadow-lg shadow-primary/20"
                >
                  {saving ? "Saving Preferences…" : "Save Automation Settings"}
                </button>
              </div>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
}
