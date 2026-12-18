"use client";

import { useState } from "react";
import {
  Bot,
  Check,
  Copy,
  FileText,
  Loader2,
  RotateCcw,
  Sparkles,
  User,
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

  return (
    <div
      className={`group flex items-end gap-2.5 ${
        isUser ? "justify-end" : "justify-start"
      }`}
    >
      {!isUser && (
        <div className="hidden h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-line bg-secondary text-accent-ink sm:flex">
          <Bot className="h-4 w-4" />
        </div>
      )}

      <div
        className={`max-w-[90%] rounded-2xl px-4 py-3 text-sm leading-relaxed sm:max-w-[78%] ${
          isUser
            ? "rounded-br-sm bg-accent text-white shadow-xs"
            : "rounded-bl-sm border border-line bg-card text-ink shadow-xs"
        }`}
      >
        {message.attachmentName && (
          <div
            className={`mb-2 inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-[11px] font-medium ${
              isUser
                ? "bg-white/15 text-white"
                : "bg-success-soft text-success-ink"
            }`}
          >
            <FileText className="h-3.5 w-3.5 shrink-0" />
            <span className="truncate">{message.attachmentName}</span>
          </div>
        )}

        {isUser ? (
          <div className="whitespace-pre-wrap break-words">
            {message.content}
          </div>
        ) : (
          <div className="relative min-w-0">
            {message.content ? (
              <MarkdownContent content={message.content} />
            ) : null}
            {isStreaming &&
              (message.content ? (
                <span
                  aria-label="Generating"
                  className="ml-0.5 inline-block h-4 w-0.5 animate-pulse bg-accent align-middle"
                />
              ) : (
                <span className="inline-flex items-center gap-2 text-muted">
                  <Loader2 className="h-4 w-4 animate-spin text-accent-ink" />
                  EduGenius AI is thinking...
                </span>
              ))}
          </div>
        )}

        {/* Footer: Timestamp, Provider & Actions */}
        <div
          className={`mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] ${
            isUser ? "text-white/75" : "text-muted"
          }`}
        >
          <div className="flex items-center gap-1.5">
            {!isUser && message.provider && (
              <>
                <Sparkles className="h-3 w-3 text-accent-ink" />
                <span>{message.provider}</span>
                <span>•</span>
              </>
            )}
            {timeLabel && <span>{timeLabel}</span>}
          </div>

          {!isUser && message.content && !isStreaming && (
            <div className="flex items-center gap-1 opacity-100 transition-opacity sm:opacity-0 sm:group-hover:opacity-100 sm:focus-within:opacity-100">
              <button
                type="button"
                onClick={handleCopy}
                className="inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] font-medium text-muted transition hover:bg-secondary hover:text-ink"
                title="Copy response"
                aria-label="Copy response"
              >
                {copied ? (
                  <>
                    <Check className="h-3 w-3 text-success-ink" />
                    <span className="text-success-ink">Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="h-3 w-3" />
                    <span>Copy</span>
                  </>
                )}
              </button>

              {canRegenerate && onRegenerate && (
                <button
                  type="button"
                  onClick={onRegenerate}
                  className="inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] font-medium text-muted transition hover:bg-secondary hover:text-ink"
                  title="Regenerate response"
                  aria-label="Regenerate response"
                >
                  <RotateCcw className="h-3 w-3" />
                  <span>Regenerate</span>
                </button>
              )}
            </div>
          )}
        </div>
      </div>

      {isUser && (
        <div className="hidden h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-accent text-white shadow-xs sm:flex">
          <User className="h-4 w-4" />
        </div>
      )}
    </div>
  );
}
