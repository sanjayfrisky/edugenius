"use client";

import { useRef } from "react";
import { FileText, Loader2, Sparkles, X } from "lucide-react";
import ChatInput from "@/components/ChatInput";
import ChatWindow from "@/components/ChatWindow";
import {
  Conversation,
  DifficultyLevel,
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
  hasStudyPack: boolean;
  isSending: boolean;
  isUploadingPdf: boolean;
  ingestionStatus: string | null;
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
  onOpenDashboardTab,
  studyDocuments,
  selectedDocumentId,
  onSelectStudyDocument,
  isLoadingStudyDocuments,
  hasStudyPack,
  isSending,
  isUploadingPdf,
  ingestionStatus,
  isGeneratingPack,
  errorMessage,
}: ChatViewProps) {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const messages = conversation?.messages ?? [];

  return (
    <div className="flex h-[calc(100vh-4rem)] flex-col bg-main">
      {/* Attached PDF / Study Context Banner */}
      {conversation?.contextText && (
        <div className="border-b border-line bg-success-soft px-4 py-2.5">
          <div className="mx-auto flex max-w-3xl flex-wrap items-center justify-between gap-2">
            <div className="flex min-w-0 items-center gap-2 text-xs text-success-ink">
              <FileText className="h-4 w-4 shrink-0" />
              <span className="truncate font-semibold">
                {conversation.attachmentName || "Study Context Attached"}
              </span>
              <span className="shrink-0 opacity-80">
                ({conversation.contextText.length.toLocaleString()} chars)
              </span>
              <button
                type="button"
                onClick={onClearAttachment}
                className="rounded p-0.5 hover:bg-black/5 dark:hover:bg-white/10"
                title="Remove attached context"
                aria-label="Remove attached context"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>

            <button
              type="button"
              onClick={onGenerateStudyPackFromContext}
              disabled={isGeneratingPack}
              className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-3 py-1 text-xs font-semibold text-white shadow-xs transition hover:bg-accent-hover disabled:opacity-60"
            >
              {isGeneratingPack ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Sparkles className="h-3.5 w-3.5" />
              )}
              {isGeneratingPack
                ? "Generating Study Pack..."
                : "Generate Full Study Guide"}
            </button>
          </div>
        </div>
      )}

      {/* Study Document Context Selector */}
      <div className="border-b border-line bg-card px-4 py-2.5">
        <div className="mx-auto flex max-w-3xl flex-wrap items-center gap-2">
          <label
            htmlFor="rag-study-document"
            className="text-xs font-semibold text-muted"
          >
            Ask about a study document
          </label>
          <select
            id="rag-study-document"
            value={selectedDocumentId}
            onChange={(event) => onSelectStudyDocument(event.target.value)}
            disabled={isLoadingStudyDocuments || studyDocuments.length === 0}
            className="min-w-44 max-w-full rounded-lg border border-line bg-main px-3 py-1.5 text-xs text-ink outline-none focus:border-accent focus:ring-2 focus:ring-accent/15 disabled:opacity-60"
          >
            <option value="">Use attached context or general chat</option>
            {studyDocuments.map((doc) => (
              <option key={doc.id} value={doc.id}>
                {doc.name}
              </option>
            ))}
          </select>
          {isLoadingStudyDocuments && (
            <span className="inline-flex items-center gap-1.5 text-xs text-muted">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              Loading documents...
            </span>
          )}
          {!isLoadingStudyDocuments && studyDocuments.length === 0 && (
            <span className="text-xs text-muted">
              No uploaded study documents found. You can still attach a PDF for
              this chat.
            </span>
          )}
        </div>
      </div>

      {ingestionStatus && (
        <div className="border-b border-line bg-card px-4 py-2 text-center text-xs text-muted" role="status">
          PDF indexing status: {ingestionStatus}
        </div>
      )}

      {/* Scrollable Chat Messages Area */}
      <ChatWindow
        messages={messages}
        isSending={isSending}
        hasStudyPack={hasStudyPack}
        errorMessage={errorMessage}
        onSendMessage={onSendMessage}
        onOpenDashboardTab={onOpenDashboardTab}
        onTriggerPdfUpload={() => fileInputRef.current?.click()}
      />

      {/* Bottom Message Input Bar */}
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
