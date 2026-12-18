"use client";

import { useEffect, useRef } from "react";
import {
  AlertCircle,
  BookOpen,
  ClipboardCheck,
  Sparkles,
  Upload,
} from "lucide-react";
import MessageBubble from "@/components/MessageBubble";
import { ChatMessage } from "@/types/study-pack";

interface ChatWindowProps {
  messages: ChatMessage[];
  isSending: boolean;
  hasStudyPack: boolean;
  errorMessage: string | null;
  onSendMessage: (text: string) => Promise<void>;
  onOpenDashboardTab: (tab: "generate" | "materials" | "quiz") => void;
  onTriggerPdfUpload: () => void;
}

const SUGGESTED_PROMPTS = [
  "Explain the key concepts from my uploaded lecture in simple terms.",
  "Create 5 quick revision flashcards on the main topics.",
  "What are the most likely exam questions from this material?",
];

export default function ChatWindow({
  messages,
  isSending,
  hasStudyPack,
  errorMessage,
  onSendMessage,
  onOpenDashboardTab,
  onTriggerPdfUpload,
}: ChatWindowProps) {
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const lastMessageContent = messages[messages.length - 1]?.content;

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({
      behavior: isSending ? "auto" : "smooth",
    });
  }, [messages.length, lastMessageContent, isSending]);

  const lastUserMessage = [...messages]
    .reverse()
    .find((m) => m.role === "user");

  return (
    <div className="flex-1 overflow-y-auto px-3 py-6 sm:px-6">
      <div className="mx-auto max-w-3xl space-y-5">
        {messages.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-8 text-center sm:py-14">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-accent text-white shadow-sm">
              <Sparkles className="h-7 w-7" />
            </div>

            <h1 className="mt-5 text-2xl font-bold tracking-tight text-ink sm:text-3xl">
              How can I help you study today?
            </h1>
            <p className="mt-2 max-w-lg text-sm text-muted">
              Ask any educational question, attach a lecture PDF for grounded
              Q&amp;A, or launch your full AI Study Guide, 20 MCQs, and
              Flashcard materials.
            </p>

            {/* Quick-access Feature Cards */}
            <div className="mt-7 grid w-full gap-3 sm:grid-cols-2">
              <button
                type="button"
                onClick={() => onOpenDashboardTab("generate")}
                className="saas-card saas-card-interactive flex items-start gap-3 p-4 text-left"
              >
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-success-soft text-success-ink">
                  <Sparkles className="h-4 w-4" />
                </div>
                <div>
                  <p className="text-sm font-semibold text-ink">
                    Generate Study Guide
                  </p>
                  <p className="mt-0.5 text-xs text-muted">
                    Notes, 20 MCQs, 5 short Q&amp;As, glossary &amp; study order
                  </p>
                </div>
              </button>

              <button
                type="button"
                onClick={onTriggerPdfUpload}
                className="saas-card saas-card-interactive flex items-start gap-3 p-4 text-left"
              >
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-lavender-soft text-lavender-ink">
                  <Upload className="h-4 w-4" />
                </div>
                <div>
                  <p className="text-sm font-semibold text-ink">
                    Upload Lecture PDF
                  </p>
                  <p className="mt-0.5 text-xs text-muted">
                    Extract up to 15 pages &amp; chat directly with your notes
                  </p>
                </div>
              </button>

              <button
                type="button"
                onClick={() => onOpenDashboardTab("materials")}
                className="saas-card saas-card-interactive flex items-start gap-3 p-4 text-left"
              >
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-line bg-secondary text-accent-ink">
                  <BookOpen className="h-4 w-4" />
                </div>
                <div>
                  <p className="text-sm font-semibold text-ink">
                    My Study Materials
                    {hasStudyPack && (
                      <span className="ml-2 rounded-full bg-success-soft px-2 py-0.5 text-[10px] font-semibold text-success-ink">
                        Ready
                      </span>
                    )}
                  </p>
                  <p className="mt-0.5 text-xs text-muted">
                    View summaries, glossary &amp; export PDF / CSV / TXT
                  </p>
                </div>
              </button>

              <button
                type="button"
                onClick={() => onOpenDashboardTab("quiz")}
                className="saas-card saas-card-interactive flex items-start gap-3 p-4 text-left"
              >
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-success-soft text-success-ink">
                  <ClipboardCheck className="h-4 w-4" />
                </div>
                <div>
                  <p className="text-sm font-semibold text-ink">
                    20-MCQ Interactive Quiz
                  </p>
                  <p className="mt-0.5 text-xs text-muted">
                    Practice exam-style questions with instant explanations
                  </p>
                </div>
              </button>
            </div>

            {/* Suggested Prompts */}
            <div className="mt-6 flex flex-wrap justify-center gap-2">
              {SUGGESTED_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => onSendMessage(prompt)}
                  className="rounded-full border border-line bg-card px-3.5 py-1.5 text-xs font-medium text-muted transition hover:border-line-strong hover:bg-secondary hover:text-ink"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg, messageIndex) => {
            const isLastAssistant =
              msg.role === "assistant" && messageIndex === messages.length - 1;
            const isStreamingMessage = isSending && isLastAssistant;

            return (
              <MessageBubble
                key={msg.id}
                message={msg}
                isStreaming={isStreamingMessage}
                canRegenerate={Boolean(
                  isLastAssistant && lastUserMessage && !isSending
                )}
                onRegenerate={
                  lastUserMessage
                    ? () => {
                        void onSendMessage(lastUserMessage.content);
                      }
                    : undefined
                }
              />
            );
          })
        )}

        {errorMessage && (
          <div className="flex items-center gap-2 rounded-xl border border-line bg-error-soft px-4 py-3 text-xs font-medium text-error-ink">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{errorMessage}</span>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>
    </div>
  );
}
