"use client";

import { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  Download,
  Loader2,
  LogOut,
  Plug,
  RefreshCw,
  Server,
  Shield,
  ShieldCheck,
  Trash2,
  User,
  WifiOff,
} from "lucide-react";
import ThemePreferences from "@/components/ThemePreferences";
import NotificationPreferences from "@/components/NotificationPreferences";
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
  const apiUrl = process.env.NEXT_PUBLIC_API_URL || "Not configured";
  const driveApiUrl = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");

  const { showToast } = useToast();
  const [displayName, setDisplayName] = useState(user?.fullName ?? "");
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileStatus, setProfileStatus] = useState<string | null>(null);
  const [confirmClear, setConfirmClear] = useState(false);
  const [driveConnected, setDriveConnected] = useState<boolean | null>(null);
  const [driveBusy, setDriveBusy] = useState(false);
  const [driveMessage, setDriveMessage] = useState<string | null>(null);

  const getDriveSessionToken = useCallback(async () => {
    const supabase = createClient();
    const { data, error } = await supabase.auth.getSession();
    if (error || !data.session?.access_token) {
      throw new Error("Sign in again to manage Google Drive.");
    }
    return data.session.access_token;
  }, []);

  useEffect(() => {
    let active = true;
    const loadStatus = async () => {
      if (!driveApiUrl) {
        setDriveConnected(false);
        setDriveMessage("The backend address is not configured.");
        return;
      }
      try {
        const token = await getDriveSessionToken();
        const response = await fetch(`${driveApiUrl}/api/google-drive/status`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!response.ok) throw new Error("Could not load Google Drive status.");
        const data = (await response.json()) as { connected: boolean };
        if (active) setDriveConnected(data.connected);
      } catch (error) {
        if (!active) return;
        setDriveConnected(false);
        setDriveMessage(
          error instanceof Error ? error.message : "Could not load Google Drive status."
        );
      }
    };
    void loadStatus();
    return () => {
      active = false;
    };
  }, [driveApiUrl, getDriveSessionToken]);

  const handleConnectDrive = async () => {
    setDriveBusy(true);
    setDriveMessage(null);
    try {
      if (!driveApiUrl) throw new Error("The backend address is not configured.");
      const token = await getDriveSessionToken();
      const response = await fetch(`${driveApiUrl}/api/google-drive/connect`, {
        method: "POST",
        credentials: "include",
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = (await response.json()) as {
        authorization_url?: string;
        detail?: string;
      };
      if (!response.ok || !data.authorization_url) {
        throw new Error(data.detail ?? "Could not start Google Drive connection.");
      }
      window.location.assign(data.authorization_url);
    } catch (error) {
      setDriveMessage(
        error instanceof Error ? error.message : "Could not connect Google Drive."
      );
      setDriveBusy(false);
    }
  };

  const handleDisconnectDrive = async () => {
    setDriveBusy(true);
    setDriveMessage(null);
    try {
      if (!driveApiUrl) throw new Error("The backend address is not configured.");
      const token = await getDriveSessionToken();
      const response = await fetch(`${driveApiUrl}/api/google-drive/disconnect`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = (await response.json()) as {
        google_revocation_confirmed?: boolean;
        detail?: string;
      };
      if (!response.ok) throw new Error(data.detail ?? "Could not disconnect Google Drive.");
      setDriveConnected(false);
      setDriveMessage(
        data.google_revocation_confirmed
          ? "Google Drive disconnected."
          : "Google Drive disconnected here. Google could not confirm remote revocation."
      );
    } catch (error) {
      setDriveMessage(
        error instanceof Error ? error.message : "Could not disconnect Google Drive."
      );
    } finally {
      setDriveBusy(false);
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

      <ThemePreferences />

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
        <NotificationPreferences />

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

            <div className="mt-4 rounded-xl border border-line bg-main p-3.5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-sm font-semibold text-ink">Google Drive</p>
                  <p className="mt-1 text-xs text-muted">
                    Connect your own Drive account for read access in EduGenius.
                    Google OAuth tokens stay on the backend.
                  </p>
                </div>
                <span className="rounded-full bg-secondary px-2.5 py-1 text-xs font-medium text-muted">
                  {driveConnected === null
                    ? "Checking..."
                    : driveConnected
                      ? "Connected"
                      : "Not connected"}
                </span>
              </div>
              {driveMessage && (
                <p className="mt-3 text-xs text-muted" role="status">
                  {driveMessage}
                </p>
              )}
              <button
                type="button"
                disabled={driveBusy || driveConnected === null}
                onClick={driveConnected ? handleDisconnectDrive : handleConnectDrive}
                className="mt-3 inline-flex items-center gap-2 rounded-xl border border-line bg-card px-3.5 py-2 text-xs font-semibold text-ink transition hover:bg-secondary disabled:opacity-50"
              >
                {driveBusy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                {driveConnected ? "Disconnect Google Drive" : "Connect Google Drive"}
              </button>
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
