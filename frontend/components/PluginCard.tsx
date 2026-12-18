"use client";

import {
  Calendar,
  CheckCircle2,
  CircleDashed,
  FileText,
  HardDrive,
  Plug,
  Unplug,
} from "lucide-react";
import { PluginDefinition } from "@/lib/plugins";

interface PluginCardProps {
  plugin: PluginDefinition;
  onToggleConnection: (plugin: PluginDefinition) => void;
}

const ICON_MAP = {
  "hard-drive": HardDrive,
  "file-text": FileText,
  calendar: Calendar,
} as const;

export default function PluginCard({
  plugin,
  onToggleConnection,
}: PluginCardProps) {
  const Icon = ICON_MAP[plugin.iconName];
  const isConnected = plugin.status === "connected";

  return (
    <article className="saas-card saas-card-interactive flex h-full flex-col justify-between p-5">
      <div>
        <div className="flex items-start justify-between gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-line bg-secondary text-accent-ink">
            <Icon className="h-5 w-5" />
          </div>

          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${
              isConnected
                ? "bg-success-soft text-success-ink"
                : "border border-line bg-secondary text-muted"
            }`}
          >
            {isConnected ? (
              <CheckCircle2 className="h-3.5 w-3.5" />
            ) : (
              <CircleDashed className="h-3.5 w-3.5" />
            )}
            {isConnected ? "Connected" : "Not Connected"}
          </span>
        </div>

        <div className="mt-4">
          <h3 className="text-base font-semibold tracking-tight text-ink">
            {plugin.name}
          </h3>
          <span className="mt-1 inline-block rounded-md bg-lavender-soft px-2 py-0.5 text-[11px] font-medium text-lavender-ink">
            {plugin.category}
          </span>
          <p className="mt-2.5 text-sm leading-relaxed text-muted">
            {plugin.description}
          </p>
        </div>
      </div>

      <div className="mt-5 flex items-center justify-between gap-3 border-t border-line pt-4">
        <span className="text-xs text-muted">
          {plugin.isIntegrationAvailable ? "Ready to link" : "Integration pending"}
        </span>

        <button
          type="button"
          onClick={() => onToggleConnection(plugin)}
          className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
            isConnected
              ? "border border-line bg-card text-ink hover:bg-error-soft hover:text-error-ink"
              : "bg-accent text-white shadow-xs hover:bg-accent-hover"
          }`}
        >
          {isConnected ? (
            <>
              <Unplug className="h-3.5 w-3.5" />
              Disconnect
            </>
          ) : (
            <>
              <Plug className="h-3.5 w-3.5" />
              Connect
            </>
          )}
        </button>
      </div>
    </article>
  );
}
