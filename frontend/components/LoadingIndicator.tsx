"use client";

import { ReactNode } from "react";
import { Loader2, LucideIcon } from "lucide-react";

interface LoadingIndicatorProps {
  label?: string;
  size?: "sm" | "md" | "lg";
  className?: string;
}

export function LoadingIndicator({
  label = "Loading...",
  size = "md",
  className = "",
}: LoadingIndicatorProps) {
  const iconSizes = {
    sm: "h-3.5 w-3.5",
    md: "h-5 w-5",
    lg: "h-7 w-7",
  }[size];

  return (
    <div
      className={`inline-flex items-center gap-2.5 text-sm font-medium text-muted ${className}`}
      role="status"
      aria-live="polite"
    >
      <Loader2 className={`${iconSizes} animate-spin text-accent-ink`} />
      {label && <span>{label}</span>}
    </div>
  );
}

export function CardSkeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div className="saas-card animate-pulse p-6">
      <div className="flex items-center gap-3">
        <div className="h-10 w-10 rounded-xl bg-secondary" />
        <div className="flex-1 space-y-2">
          <div className="h-4 w-1/3 rounded-md bg-secondary" />
          <div className="h-3 w-1/2 rounded-md bg-secondary/70" />
        </div>
      </div>
      <div className="mt-5 space-y-2.5">
        {Array.from({ length: rows }).map((_, idx) => (
          <div
            key={idx}
            className="h-3 rounded-md bg-secondary/70"
            style={{ width: `${92 - idx * 12}%` }}
          />
        ))}
      </div>
    </div>
  );
}

export function PageSkeleton() {
  return (
    <div className="min-h-screen bg-main">
      <div className="h-16 border-b border-line bg-card px-5">
        <div className="mx-auto flex h-full max-w-7xl items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 animate-pulse rounded-xl bg-secondary" />
            <div className="h-4 w-28 animate-pulse rounded-md bg-secondary" />
          </div>
          <div className="hidden h-9 w-64 animate-pulse rounded-xl bg-secondary sm:block" />
          <div className="h-8 w-24 animate-pulse rounded-full bg-secondary" />
        </div>
      </div>
      <div className="mx-auto max-w-5xl space-y-6 px-4 py-8 sm:px-8">
        <CardSkeleton rows={2} />
        <div className="grid gap-4 sm:grid-cols-3">
          <CardSkeleton rows={1} />
          <CardSkeleton rows={1} />
          <CardSkeleton rows={1} />
        </div>
      </div>
    </div>
  );
}

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description: string;
  action?: ReactNode;
  compact?: boolean;
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
  compact = false,
}: EmptyStateProps) {
  return (
    <div
      className={`rounded-2xl border border-dashed border-line-strong bg-card text-center shadow-xs transition-colors ${
        compact ? "px-4 py-8" : "px-6 py-12"
      }`}
    >
      <div
        className={`mx-auto flex items-center justify-center rounded-2xl border border-line bg-secondary text-accent-ink ${
          compact ? "h-11 w-11" : "h-14 w-14"
        }`}
      >
        <Icon className={compact ? "h-5 w-5" : "h-7 w-7"} />
      </div>
      <h3
        className={`mt-4 font-semibold tracking-tight text-ink ${
          compact ? "text-sm" : "text-lg"
        }`}
      >
        {title}
      </h3>
      <p
        className={`mx-auto mt-1.5 max-w-md text-muted ${
          compact ? "text-xs" : "text-sm"
        }`}
      >
        {description}
      </p>
      {action && <div className="mt-6 flex justify-center">{action}</div>}
    </div>
  );
}
