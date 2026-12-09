"use client";

import { CheckCircle2, RefreshCw, Server, ShieldCheck, WifiOff } from "lucide-react";
import { HealthResponse } from "@/types/study-pack";

interface SettingsViewProps {
  health: HealthResponse | null;
  backendOnline: boolean | null;
  onRefreshHealth: () => void;
}

export default function SettingsView({
  health,
  backendOnline,
  onRefreshHealth,
}: SettingsViewProps) {
  const apiUrl =
    process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
              <Server className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-semibold text-slate-900">
                Backend Connection
              </h2>
              <p className="text-sm text-slate-500">
                FastAPI endpoint: <code className="text-xs">{apiUrl}</code>
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onRefreshHealth}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-4 w-4" />
            Check Status
          </button>
        </div>

        <div className="mt-5 rounded-xl border border-slate-200 bg-slate-50 p-4">
          <div className="flex items-center gap-2.5 text-sm font-medium">
            {backendOnline === true ? (
              <>
                <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                <span className="text-emerald-800">
                  Connected to EduGenius AI FastAPI Backend
                </span>
              </>
            ) : backendOnline === false ? (
              <>
                <WifiOff className="h-5 w-5 text-rose-600" />
                <span className="text-rose-800">
                  Backend Unreachable — ensure Uvicorn is running on port 8000
                </span>
              </>
            ) : (
              <span className="text-slate-600">Checking connection...</span>
            )}
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-semibold text-slate-900">
              AI Provider Fallback Chain
            </h2>
            <p className="text-sm text-slate-500">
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
                className="rounded-xl border border-slate-200 bg-slate-50 p-4"
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold text-slate-900">
                    {idx + 1}. {provider}
                  </span>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                      isConfigured
                        ? "bg-emerald-100 text-emerald-800"
                        : "bg-slate-200 text-slate-600"
                    }`}
                  >
                    {isConfigured ? "Configured" : "Not Set"}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
