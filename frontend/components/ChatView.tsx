"use client";

import { useRef } from "react";
import { FileText, Loader2, Sparkles, X } from "lucide-react";
import ChatInput from "@/components/ChatInput";
import ChatWindow from "@/components/ChatWindow";
import IndexingStatusBadge from "@/components/IndexingStatusBadge";
import {
  Conversation,
  DifficultyLevel,
  IngestionJobStatus,
  StudyDocumentOption,
} from "@/types/study-pack";

interface ChatViewProps {
  conversation: Conversation | null;
  difficulty: DifficultyLevel;
  onChangeDifficulty: (level: DifficultyLevel) => void;
  onSendMessage: (text: string) => Promise<void>;
  onStopGeneration: () => void;
  onAttachPdf: (file: File) => Promise<void>;
  onClearAttachment: () => void;
  onGenerateStudyPackFromContext: () => Promise<void>;
  onOpenDashboardTab: (tab: "generate" | "materials" | "quiz") => void;
  studyDocuments: StudyDocumentOption[];
  selectedDocumentId: string;
  onSelectStudyDocument: (documentId: string) => void;
  isLoadingStudyDocuments: boolean;
  isLoadingIngestionJob: boolean;
  ingestionJobDetails: IngestionJobStatus | null;
  hasStudyPack: boolean;
  isSending: boolean;
  isUploadingPdf: boolean;
  ingestionStatus: string | null;
  ingestionJobId: string | null;
  isRetryingIngestion: boolean;
  ingestionRetryError: string | null;
  ingestionRetryNotice: string | null;
  onRetryIngestion: () => Promise<void>;
  isGeneratingPack: boolean;
  errorMessage: string | null;
}

export default function ChatView({
  conversation,
  difficulty,
  onChangeDifficulty,
  onSendMessage,
  onStopGeneration,
  onAttachPdf,
  onClearAttachment,
  onGenerateStudyPackFromContext,
  studyDocuments,
  selectedDocumentId,
  onSelectStudyDocument,
  isLoadingStudyDocuments,
  isLoadingIngestionJob,
  ingestionJobDetails,
  isSending,
  isUploadingPdf,
  ingestionStatus,
  ingestionJobId,
  isRetryingIngestion,
  ingestionRetryError,
  ingestionRetryNotice,
  onRetryIngestion,
  isGeneratingPack,
  errorMessage,
}: ChatViewProps) {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const messages = conversation?.messages ?? [];
  const documentNameCounts = studyDocuments.reduce<Record<string, number>>((counts, document) => {
    counts[document.name] = (counts[document.name] ?? 0) + 1;
    return counts;
  }, {});

  return (
    <div className="flex min-h-0 flex-1 flex-col bg-main">
      {/* Single Slim Document & Indexing Toolbar */}
      <div className="shrink-0 border-b border-line bg-card px-6 py-2.5 sm:px-8">
        <div className="mx-auto flex max-w-[1100px] flex-wrap items-center justify-between gap-2">
          <div className="flex min-w-0 flex-wrap items-center gap-2.5">
            <label
              htmlFor="rag-study-document"
              className="text-[11px] font-semibold uppercase tracking-wider text-muted"
            >
              DOCUMENT
            </label>
            <select
              id="rag-study-document"
              value={selectedDocumentId}
              onChange={(event) => onSelectStudyDocument(event.target.value)}
              disabled={isLoadingStudyDocuments || studyDocuments.length === 0}
              className="h-8 min-w-44 max-w-full rounded-lg border border-line bg-main px-2.5 text-xs font-medium text-ink transition duration-150 focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20 disabled:opacity-60"
            >
              <option value="">
                {isLoadingStudyDocuments
                  ? "Loading documents..."
                  : studyDocuments.length === 0
                  ? "No uploaded documents"
                  : "Use attached context or general chat"}
              </option>
              {studyDocuments.map((doc) => (
                <option key={doc.id} value={doc.id}>
                  {documentNameCounts[doc.name] > 1
                    ? `${doc.name} (${doc.id.slice(0, 8)})`
                    : doc.name}
                </option>
              ))}
            </select>

            <IndexingStatusBadge
              isLoading={isLoadingIngestionJob}
              status={ingestionStatus}
              details={ingestionJobDetails}
              documentId={selectedDocumentId}
              jobId={ingestionJobId}
              retrying={isRetryingIngestion}
              retryError={ingestionRetryError}
              onRetry={onRetryIngestion}
            />
          </div>

          {conversation?.contextText && (
            <div className="flex min-w-0 flex-wrap items-center gap-2">
              <span className="inline-flex max-w-xs items-center gap-1.5 rounded-lg bg-accent-tint px-2.5 py-1 text-xs font-medium text-accent-ink">
                <FileText className="h-3.5 w-3.5 shrink-0" />
                <span className="truncate">
                  {conversation.attachmentName || "Attached PDF"}
                </span>
                <button
                  type="button"
                  onClick={onClearAttachment}
                  className="rounded p-0.5 hover:bg-card/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                  title="Remove attached context"
                  aria-label="Remove attached context"
                >
                  <X className="h-3 w-3" />
                </button>
              </span>

              <button
                type="button"
                onClick={onGenerateStudyPackFromContext}
                disabled={isGeneratingPack}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-accent px-3 text-xs font-semibold text-on-primary shadow-xs transition duration-150 hover:bg-accent-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:opacity-60"
              >
                {isGeneratingPack ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Sparkles className="h-3.5 w-3.5" />
                )}
                {isGeneratingPack ? "Generating..." : "Generate Study Guide"}
              </button>
            </div>
          )}
        </div>

        {(ingestionRetryError ||
          ingestionRetryNotice ||
          (ingestionStatus === "failed" && ingestionJobDetails?.diagnostic_message)) && (
          <div className="mx-auto mt-1.5 flex max-w-[1100px] flex-wrap items-center gap-2 text-xs">
            {ingestionRetryError && (
              <p className="text-error-ink" role="alert">
                {ingestionRetryError}
              </p>
            )}
            {ingestionStatus === "failed" && ingestionJobDetails?.diagnostic_message && (
              <p className="text-muted" role="note">
                {ingestionJobDetails.failed_stage && `Stage: ${ingestionJobDetails.failed_stage}. `}
                {ingestionJobDetails.diagnostic_message}
              </p>
            )}
            {ingestionRetryNotice && (
              <p className="text-accent-ink" role="status">
                {ingestionRetryNotice}
              </p>
            )}
          </div>
        )}
      </div>

      {/* Scrollable Chat Messages Area */}
      <ChatWindow
        messages={messages}
        isSending={isSending}
        errorMessage={errorMessage}
        onSendMessage={onSendMessage}
      />

      {/* Bottom Pinned Composer */}
      <ChatInput
        difficulty={difficulty}
        onChangeDifficulty={onChangeDifficulty}
        onSendMessage={onSendMessage}
        onStopGeneration={onStopGeneration}
        onAttachPdf={onAttachPdf}
        isSending={isSending}
        isUploadingPdf={isUploadingPdf}
        fileInputRef={fileInputRef}
      />
    </div>
  );
}
