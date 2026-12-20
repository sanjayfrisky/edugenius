"use client";

import { useEffect, useState } from "react";
import {
  Bell,
  CheckCircle2,
  Download,
  Loader2,
  LogOut,
  Palette,
  Plug,
  RefreshCw,
  Server,
  Shield,
  ShieldCheck,
  Trash2,
  User,
  WifiOff,
} from "lucide-react";
import ThemeToggle from "@/components/ThemeToggle";
import { ThemeIntensity, useTheme } from "@/components/ThemeProvider";
import { useToast } from "@/components/ToastProvider";
import { createClient } from "@/lib/supabase/client";
import { Conversation, HealthResponse } from "@/types/study-pack";

interface SettingsViewProps {
  health: HealthResponse | null;
  backendOnline: boolean | null;
  onRefreshHealth: () => void;
  user?: {
    id: string;
    fullName: string;
    email: string;
  };
  conversations?: Conversation[];
  onClearLocalData?: () => void;
  onOpenPlugins?: () => void;
  onLogout?: () => void;
  isLoggingOut?: boolean;
}

const NOTIF_STORAGE_KEY = "edugenius_notifications_v1";

export default function SettingsView({
  health,
  backendOnline,
  onRefreshHealth,
  user,
  conversations = [],
  onClearLocalData,
  onOpenPlugins,
  onLogout,
  isLoggingOut = false,
}: SettingsViewProps) {
  const apiUrl =
    process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

  const { intensity, setIntensity } = useTheme();
  const { showToast } = useToast();
  const [displayName, setDisplayName] = useState(user?.fullName ?? "");
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileStatus, setProfileStatus] = useState<string | null>(null);
  const [studyReminders, setStudyReminders] = useState(true);
  const [productUpdates, setProductUpdates] = useState(false);
  const [confirmClear, setConfirmClear] = useState(false);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (!active) return;
      try {
        const raw = localStorage.getItem(NOTIF_STORAGE_KEY);
        if (raw) {
          const parsed = JSON.parse(raw);
          if (typeof parsed.studyReminders === "boolean") {
            setStudyReminders(parsed.studyReminders);
          }
          if (typeof parsed.productUpdates === "boolean") {
            setProductUpdates(parsed.productUpdates);
          }
        }
      } catch {
        // Ignore storage errors
      }
    });
    return () => {
      active = false;
    };
  }, []);

  const persistNotifs = (nextReminders: boolean, nextUpdates: boolean) => {
    try {
      localStorage.setItem(
        NOTIF_STORAGE_KEY,
        JSON.stringify({
          studyReminders: nextReminders,
          productUpdates: nextUpdates,
        })
      );
    } catch {
      // Ignore storage errors
    }
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = displayName.trim();
    if (!trimmed) return;
    setSavingProfile(true);
    setProfileStatus(null);
    try {
      const supabase = createClient();
      const { error } = await supabase.auth.updateUser({
        data: { full_name: trimmed },
      });
      if (error) {
        setProfileStatus(error.message);
      } else {
        setProfileStatus("Profile updated successfully.");
      }
    } catch (err) {
      setProfileStatus(
        err instanceof Error ? err.message : "Could not update profile."
      );
    } finally {
      setSavingProfile(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Profile & Account Information */}
      {user && (
        <section className="saas-card p-6">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-line bg-secondary text-accent-ink">
              <User className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-semibold text-ink">
                Profile &amp; Account Information
              </h2>
              <p className="text-sm text-muted">
                Manage your student profile and Supabase account details.
              </p>
            </div>
          </div>

          <form
            onSubmit={handleSaveProfile}
            className="mt-5 grid gap-4 sm:grid-cols-2"
          >
            <div>
              <label
                htmlFor="settings-display-name"
                className="block text-xs font-semibold text-muted"
              >
                Full Name
              </label>
              <input
                id="settings-display-name"
                type="text"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-line bg-main px-3.5 py-2 text-sm text-ink focus:border-accent focus:bg-card focus:outline-none focus:ring-2 focus:ring-accent/15"
              />
            </div>

            <div>
              <label
                htmlFor="settings-email"
                className="block text-xs font-semibold text-muted"
              >
                Email Address
              </label>
              <input
                id="settings-email"
                type="email"
                readOnly
                value={user.email}
                className="mt-1.5 w-full rounded-xl border border-line bg-secondary/60 px-3.5 py-2 text-sm text-muted focus:outline-none"
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 sm:col-span-2">
              <span className="text-xs text-muted">
                Account ID:{" "}
                <code className="font-mono">{user.id.slice(0, 8)}...</code>
              </span>
              <div className="flex items-center gap-3">
                {profileStatus && (
                  <span className="text-xs font-medium text-accent-ink">
                    {profileStatus}
                  </span>
                )}
                <button
                  type="submit"
                  disabled={savingProfile || !displayName.trim()}
                  className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2 text-xs font-semibold text-on-primary transition hover:bg-accent-hover disabled:opacity-50"
                >
                  {savingProfile && (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  )}
                  Save Profile
                </button>
              </div>
            </div>
          </form>
        </section>
      )}

      {/* Appearance & Theme Intensity */}
      <section className="saas-card space-y-5 p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent-tint text-highlight">
              <Palette className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-semibold text-ink">
                Appearance &amp; Theme
              </h2>
              <p className="text-sm text-muted">
                Choose Light, Dark, or follow your system preference.
              </p>
            </div>
          </div>

          <ThemeToggle variant="segmented" />
        </div>

        <div className="flex flex-col gap-3 border-t border-line pt-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="text-sm font-medium text-ink">Theme Intensity</p>
            <p className="text-xs text-muted">
              Adjust ambient aubergine glow and perspective grid contrast.
            </p>
          </div>
          <div
            role="radiogroup"
            aria-label="Theme intensity"
            className="inline-flex gap-1 rounded-xl border border-line bg-secondary p-1"
          >
            {(["subtle", "balanced", "vivid"] as ThemeIntensity[]).map((lvl) => (
              <button
                key={lvl}
                type="button"
                role="radio"
                aria-checked={intensity === lvl}
                onClick={() => setIntensity(lvl)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold capitalize transition ${
                  intensity === lvl
                    ? "bg-card text-ink shadow-xs"
                    : "text-muted hover:text-ink"
                }`}
              >
                {lvl}
              </button>
            ))}
          </div>
        </div>
      </section>

      {/* Export Chat & Local Data Management */}
      <section className="saas-card p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-base font-semibold text-ink">
              Conversation Export &amp; Workspace Data
            </h2>
            <p className="text-xs text-muted">
              Export your real chat history ({conversations.length}{" "}
              {conversations.length === 1 ? "conversation" : "conversations"}) or clear local study cache.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={conversations.length === 0}
              onClick={() => {
                const payload = JSON.stringify(conversations, null, 2);
                const blob = new Blob([payload], { type: "application/json" });
                const url = URL.createObjectURL(blob);
                const a = document.createElement("a");
                a.href = url;
                a.download = "edugenius_conversations.json";
                a.click();
                URL.revokeObjectURL(url);
                showToast("Exported conversations to JSON.", "success");
              }}
              className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-card px-3.5 py-2 text-xs font-semibold text-ink transition hover:bg-secondary disabled:opacity-40"
            >
              <Download className="h-3.5 w-3.5" />
              Export Chat JSON
            </button>

            {onClearLocalData && !confirmClear && (
              <button
                type="button"
                onClick={() => setConfirmClear(true)}
                className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-card px-3.5 py-2 text-xs font-semibold text-error-ink transition hover:bg-error-soft"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Clear Local Data
              </button>
            )}

            {onClearLocalData && confirmClear && (
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    onClearLocalData();
                    setConfirmClear(false);
                    showToast("Cleared local study packs and quiz history.", "info");
                  }}
                  className="inline-flex items-center gap-1 rounded-xl bg-error-soft px-3 py-2 text-xs font-semibold text-error-ink"
                >
                  Confirm Clear
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmClear(false)}
                  className="rounded-xl border border-line px-3 py-2 text-xs text-muted hover:text-ink"
                >
                  Cancel
                </button>
              </div>
            )}
          </div>
        </div>
      </section>

      {/* Notification Preferences & Connected Integrations */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="saas-card p-6">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-line bg-secondary text-accent-ink">
              <Bell className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-ink">
                Notification Preferences
              </h2>
              <p className="text-xs text-muted">
                Saved locally for your study workspace.
              </p>
            </div>
          </div>

          <div className="mt-4 space-y-3">
            <label className="flex cursor-pointer items-center justify-between gap-3 rounded-xl border border-line bg-main p-3">
              <div>
                <p className="text-sm font-medium text-ink">
                  Study Guide Completion Alerts
                </p>
                <p className="text-xs text-muted">
                  Show status updates when long PDFs finish processing.
                </p>
              </div>
              <input
                type="checkbox"
                checked={studyReminders}
                onChange={(e) => {
                  setStudyReminders(e.target.checked);
                  persistNotifs(e.target.checked, productUpdates);
                }}
                className="h-4 w-4 rounded border-line-strong accent-[var(--accent-primary)]"
              />
            </label>

            <label className="flex cursor-pointer items-center justify-between gap-3 rounded-xl border border-line bg-main p-3">
              <div>
                <p className="text-sm font-medium text-ink">
                  Quiz &amp; Revision Tips
                </p>
                <p className="text-xs text-muted">
                  Display helpful study order reminders after quizzes.
                </p>
              </div>
              <input
                type="checkbox"
                checked={productUpdates}
                onChange={(e) => {
                  setProductUpdates(e.target.checked);
                  persistNotifs(studyReminders, e.target.checked);
                }}
                className="h-4 w-4 rounded border-line-strong accent-[var(--accent-primary)]"
              />
            </label>
          </div>
        </section>

        <section className="saas-card flex flex-col justify-between p-6">
          <div>
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-success-soft text-success-ink">
                <Plug className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-base font-semibold text-ink">
                  Connected Integrations
                </h2>
                <p className="text-xs text-muted">
                  Manage Google Drive, Notion, and Google Calendar connectors.
                </p>
              </div>
            </div>

            <div className="mt-4 rounded-xl border border-line bg-main p-3.5 text-xs text-muted">
              No third-party plugins are connected yet. Visit the Plugins &amp;
              Integrations hub to inspect available connectors.
            </div>
          </div>

          {onOpenPlugins && (
            <button
              type="button"
              onClick={onOpenPlugins}
              className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-xl border border-line bg-card px-4 py-2 text-xs font-semibold text-ink transition hover:bg-secondary"
            >
              <Plug className="h-3.5 w-3.5" />
              Open Plugins &amp; Integrations
            </button>
          )}
        </section>
      </div>

      {/* Backend Connection */}
      <section className="saas-card p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-line bg-secondary text-accent-ink">
              <Server className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-semibold text-ink">
                Backend Connection
              </h2>
              <p className="text-sm text-muted">
                FastAPI endpoint: <code className="text-xs">{apiUrl}</code>
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onRefreshHealth}
            className="inline-flex items-center gap-2 rounded-xl border border-line bg-card px-4 py-2 text-sm font-medium text-ink transition hover:bg-secondary"
          >
            <RefreshCw className="h-4 w-4" />
            Check Status
          </button>
        </div>

        <div className="mt-5 rounded-xl border border-line bg-main p-4">
          <div className="flex items-center gap-2.5 text-sm font-medium">
            {backendOnline === true ? (
              <>
                <CheckCircle2 className="h-5 w-5 text-success-ink" />
                <span className="text-success-ink">
                  Connected to EduGenius AI FastAPI Backend
                </span>
              </>
            ) : backendOnline === false ? (
              <>
                <WifiOff className="h-5 w-5 text-error-ink" />
                <span className="text-error-ink">
                  Backend Unreachable — ensure Uvicorn is running on port 8000
                </span>
              </>
            ) : (
              <span className="text-muted">Checking connection...</span>
            )}
          </div>
        </div>
      </section>

      {/* AI Provider Fallback Chain */}
      <section className="saas-card p-6">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-success-soft text-success-ink">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-semibold text-ink">
              AI Provider Fallback Chain
            </h2>
            <p className="text-sm text-muted">
              API keys remain securely on the Python backend in <code>.env</code>.
            </p>
          </div>
        </div>

        <div className="mt-5 grid gap-3 sm:grid-cols-3">
          {["Gemini", "Groq", "Mistral"].map((provider, idx) => {
            const isConfigured =
              health?.configured_providers.includes(provider) ?? false;
            return (
              <div
                key={provider}
                className="rounded-xl border border-line bg-main p-4"
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold text-ink">
                    {idx + 1}. {provider}
                  </span>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                      isConfigured
                        ? "bg-success-soft text-success-ink"
                        : "bg-secondary text-muted"
                    }`}
                  >
                    {isConfigured ? "Configured" : "Not Set"}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Authentication & Sign Out */}
      {onLogout && (
        <section className="saas-card p-6">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-error-soft text-error-ink">
                <Shield className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-base font-semibold text-ink">
                  Authentication &amp; Session
                </h2>
                <p className="text-xs text-muted">
                  Signed in via Supabase Auth. End your session securely on this
                  device.
                </p>
              </div>
            </div>

            <button
              type="button"
              onClick={onLogout}
              disabled={isLoggingOut}
              className="inline-flex items-center justify-center gap-2 rounded-xl border border-line bg-error-soft px-4 py-2 text-xs font-semibold text-error-ink transition hover:opacity-90 disabled:opacity-60"
            >
              {isLoggingOut ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <LogOut className="h-3.5 w-3.5" />
              )}
              {isLoggingOut ? "Signing out..." : "Sign out"}
            </button>
          </div>
        </section>
      )}
    </div>
  );
}
