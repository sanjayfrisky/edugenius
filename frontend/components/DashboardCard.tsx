"use client";

import { ReactNode } from "react";
import { LucideIcon } from "lucide-react";

interface DashboardCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  icon: LucideIcon;
  accent?: "green" | "lavender" | "neutral";
  footer?: ReactNode;
}

const ACCENT_CLASSES = {
  green: "bg-success-soft text-success-ink border-line",
  lavender: "bg-lavender-soft text-lavender-ink border-line",
  neutral: "bg-secondary text-accent-ink border-line",
};

export default function DashboardCard({
  title,
  value,
  subtitle,
  icon: Icon,
  accent = "green",
  footer,
}: DashboardCardProps) {
  return (
    <div className="saas-card p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-medium text-muted">{title}</p>
          <p className="mt-1.5 truncate text-2xl font-bold tracking-tight text-ink">
            {value}
          </p>
          {subtitle && (
            <p className="mt-1 truncate text-xs text-muted">{subtitle}</p>
          )}
        </div>
        <div
          className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border ${ACCENT_CLASSES[accent]}`}
        >
          <Icon className="h-5 w-5" />
        </div>
      </div>
      {footer && (
        <div className="mt-3 border-t border-line pt-3 text-xs text-muted">
          {footer}
        </div>
      )}
    </div>
  );
}
