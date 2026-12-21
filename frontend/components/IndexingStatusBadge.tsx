"use client";

import { AlertCircle, CheckCircle2, Loader2, RefreshCw } from "lucide-react";
import { IngestionJobStatus } from "@/types/study-pack";

interface IndexingStatusBadgeProps {
  isLoading: boolean;
  status: string | null;
  details: IngestionJobStatus | null;
  documentId: string;
  jobId: string | null;
  retrying: boolean;
  retryError: string | null;
  onRetry: () => Promise<void>;
}

export default function IndexingStatusBadge({
  isLoading,
  status,
  details,
  documentId,
  jobId,
  retrying,
  retryError,
  onRetry,
}: IndexingStatusBadgeProps) {
  if (isLoading) {
    return <span role="status" className="inline-flex items-center gap-1.5 rounded-full border border-line bg-secondary px-2.5 py-1 text-xs font-medium text-muted"><Loader2 className="h-3.5 w-3.5 animate-spin" />Checking index...</span>;
  }
  if (status === "completed") {
    const processed = details?.processed_chunks ?? 0;
    const total = details?.total_chunks ?? processed;
    return <span role="status" className="inline-flex items-center gap-1.5 rounded-full border border-highlight/30 bg-accent-tint px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-ink"><CheckCircle2 className="h-3.5 w-3.5 text-highlight" />INDEXED · {processed}/{total} CHUNKS</span>;
  }
  if (status === "processing" || status === "pending") {
    const processed = details?.processed_chunks ?? 0;
    const total = details?.total_chunks ?? 0;
    return <span role="status" className="inline-flex items-center gap-1.5 rounded-full border border-line bg-secondary px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-ink"><Loader2 className="h-3.5 w-3.5 animate-spin text-highlight" />{total > 0 ? `INDEXING · ${processed}/${total} CHUNKS` : `INDEXING (${status.toUpperCase()})`}</span>;
  }
  if (status === "failed") {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <span role="status" className="inline-flex items-center gap-1.5 rounded-full bg-error-soft px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-error-ink"><AlertCircle className="h-3.5 w-3.5" />INDEXING FAILED</span>
        {jobId && <button type="button" onClick={onRetry} disabled={retrying} className="inline-flex items-center gap-1 rounded-lg border border-line bg-card px-2.5 py-1 text-xs font-semibold text-ink transition duration-150 hover:border-accent hover:text-accent-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:cursor-wait disabled:opacity-60">{retrying ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}{retrying ? "Retrying..." : "Retry"}</button>}
      </div>
    );
  }
  if (documentId && !retryError) {
    return <span role="status" className="inline-flex items-center rounded-full border border-line bg-secondary px-2.5 py-1 text-xs text-muted">Not indexed yet</span>;
  }
  return null;
}
