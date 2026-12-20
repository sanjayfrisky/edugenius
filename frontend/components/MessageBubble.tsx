"use client";

import { useState } from "react";
import {
  Bot,
  Check,
  Copy,
  FileText,
  RotateCcw,
  Sparkles,
} from "lucide-react";
import MarkdownContent from "@/components/MarkdownContent";
import { ChatMessage } from "@/types/study-pack";

interface MessageBubbleProps {
  message: ChatMessage;
  isStreaming?: boolean;
  canRegenerate?: boolean;
  onRegenerate?: () => void;
}

function formatMessageTime(isoDate: string): string {
  try {
    return new Date(isoDate).toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return "";
  }
}

export default function MessageBubble({
  message,
  isStreaming = false,
  canRegenerate = false,
  onRegenerate,
}: MessageBubbleProps) {
  const [copied, setCopied] = useState(false);
  const isUser = message.role === "user";
  const timeLabel = formatMessageTime(message.createdAt);

  const handleCopy = async () => {
    if (!message.content) return;
    try {
      await navigator.clipboard.writeText(message.content);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Ignore clipboard permission errors
    }
  };

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-accent px-4 py-3 text-[15px] leading-relaxed text-on-primary shadow-[var(--card-shadow)] sm:max-w-[72%]">
          {message.attachmentName && (
            <div className="mb-2 inline-flex items-center gap-1.5 rounded-lg bg-on-primary/15 px-2.5 py-1 text-xs font-medium text-on-primary">
              <FileText className="h-3.5 w-3.5 shrink-0" />
              <span className="truncate">{message.attachmentName}</span>
            </div>
          )}
          <div className="whitespace-pre-wrap break-words">{message.content}</div>
          {timeLabel && (
            <div className="mt-1.5 text-right text-[11px] text-on-primary/75">
              {timeLabel}
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <article className="group w-full rounded-2xl border border-line bg-card p-5 text-ink shadow-[var(--card-shadow)] transition-colors duration-150 sm:p-6">
      <div className="flex items-start gap-3">
        <div className="hidden h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-accent-tint text-accent-ink sm:flex">
          <Bot className="h-4 w-4" />
        </div>

        <div className="min-w-0 flex-1">
          {message.attachmentName && (
            <div className="mb-3 inline-flex items-center gap-1.5 rounded-lg bg-accent-tint px-2.5 py-1 text-xs font-medium text-accent-ink">
              <FileText className="h-3.5 w-3.5 shrink-0" />
              <span className="truncate">{message.attachmentName}</span>
            </div>
          )}

          <div className="relative min-w-0 text-[16px] leading-[1.7] text-ink">
            {message.content ? (
              <MarkdownContent content={message.content} sources={message.sources} />
            ) : null}

            {isStreaming &&
              (message.content ? (
                <span
                  aria-label="Generating"
                  className="ml-0.5 inline-block h-4 w-0.5 animate-pulse bg-accent align-middle"
                />
              ) : (
                <div
                  className="flex items-center gap-2 py-1 text-sm text-muted"
                  role="status"
                  aria-live="polite"
                >
                  <span className="flex items-center gap-1">
                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-accent [animation-delay:-0.3s]" />
                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-accent [animation-delay:-0.15s]" />
                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-accent" />
                  </span>
                  <span>EduGenius AI is thinking...</span>
                </div>
              ))}
          </div>

          {/* Compact Footer: Provider Badge, Timestamp & Actions */}
          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3 text-xs text-muted">
            <div className="flex items-center gap-2">
              {message.provider && (
                <span className="inline-flex items-center gap-1 rounded-md bg-secondary px-2 py-0.5 text-[11px] font-semibold text-ink">
                  <Sparkles className="h-3 w-3 text-accent-ink" />
                  {message.provider}
                </span>
              )}
              {timeLabel && <span>{timeLabel}</span>}
            </div>

            {message.content && !isStreaming && (
              <div className="flex items-center gap-1 opacity-100 transition-opacity duration-150 sm:opacity-0 sm:group-hover:opacity-100 sm:focus-within:opacity-100">
                <button
                  type="button"
                  onClick={handleCopy}
                  className="inline-flex h-7 items-center gap-1 rounded-lg px-2 text-xs font-medium text-muted transition duration-150 hover:bg-secondary hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                  title="Copy response"
                  aria-label="Copy response"
                >
                  {copied ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-accent-ink" />
                      <span className="text-accent-ink">Copied</span>
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5" />
                      <span>Copy</span>
                    </>
                  )}
                </button>

                {canRegenerate && onRegenerate && (
                  <button
                    type="button"
                    onClick={onRegenerate}
                    className="inline-flex h-7 items-center gap-1 rounded-lg px-2 text-xs font-medium text-muted transition duration-150 hover:bg-secondary hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                    title="Regenerate response"
                    aria-label="Regenerate response"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    <span>Regenerate</span>
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </article>
  );
}
