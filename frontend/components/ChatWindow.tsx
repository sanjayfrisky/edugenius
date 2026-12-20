"use client";

import { useEffect, useRef } from "react";
import { AlertCircle, BookOpen, HelpCircle, ListChecks, Sparkles } from "lucide-react";
import MessageBubble from "@/components/MessageBubble";
import { useToast } from "@/components/ToastProvider";
import { ChatMessage } from "@/types/study-pack";

interface ChatWindowProps {
  messages: ChatMessage[];
  isSending: boolean;
  errorMessage: string | null;
  onSendMessage: (text: string) => Promise<void>;
}

const QUICK_ACTION_CARDS = [
  {
    prompt: "Summarise this PDF in key points.",
    label: "Summarise",
    icon: Sparkles,
  },
  {
    prompt: "Create a practice quiz from my notes.",
    label: "Practice Quiz",
    icon: ListChecks,
  },
  {
    prompt: "Explain this like I'm a beginner.",
    label: "Beginner Mode",
    icon: HelpCircle,
  },
  {
    prompt: "List all key definitions.",
    label: "Key Definitions",
    icon: BookOpen,
  },
];

export default function ChatWindow({
  messages,
  isSending,
  errorMessage,
  onSendMessage,
}: ChatWindowProps) {
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const lastToastErrorRef = useRef<string | null>(null);
  const { showToast } = useToast();
  const lastMessageContent = messages[messages.length - 1]?.content;

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({
      behavior: isSending ? "auto" : "smooth",
    });
  }, [messages.length, lastMessageContent, isSending]);

  useEffect(() => {
    if (errorMessage && errorMessage !== lastToastErrorRef.current) {
      lastToastErrorRef.current = errorMessage;
      showToast(errorMessage, "error");
    } else if (!errorMessage) {
      lastToastErrorRef.current = null;
    }
  }, [errorMessage, showToast]);

  const lastUserMessage = [...messages]
    .reverse()
    .find((m) => m.role === "user");

  return (
    <div className="aubergine-stage relative min-h-0 flex-1 overflow-y-auto px-6 py-6 sm:px-8">
      {messages.length === 0 && (
        <div className="aubergine-perspective-grid" aria-hidden="true" />
      )}

      <div className="relative z-10 mx-auto max-w-[1100px] space-y-6">
        {messages.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-10 text-center sm:py-14">
            <p className="text-[11px] font-semibold uppercase tracking-[0.26em] text-highlight">
              INTELLIGENT STUDY PERFORMANCE
            </p>

            <h1 className="mt-4 text-5xl font-black uppercase leading-[0.95] tracking-tight sm:text-6xl">
              <span className="block text-ink">LEARN</span>
              <span className="hero-outline-text block">BEYOND.</span>
            </h1>

            <p className="mt-4 max-w-lg text-sm leading-relaxed text-muted">
              Select an indexed lecture PDF above or attach a document below to
              ask grounded questions with verified page-level citations.
            </p>

            <div className="mt-8 grid w-full max-w-2xl gap-3 sm:grid-cols-2">
              {QUICK_ACTION_CARDS.map((card) => {
                const Icon = card.icon;
                return (
                  <button
                    key={card.prompt}
                    type="button"
                    onClick={() => onSendMessage(card.prompt)}
                    className="saas-card saas-card-interactive flex items-start gap-3 p-4 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-highlight"
                  >
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-accent-tint text-highlight">
                      <Icon className="h-4 w-4" />
                    </div>
                    <div className="min-w-0">
                      <span className="block text-[10px] font-semibold uppercase tracking-[0.16em] text-muted">
                        {card.label}
                      </span>
                      <span className="mt-0.5 block text-sm font-medium text-ink">
                        {card.prompt}
                      </span>
                    </div>
                  </button>
                );
              })}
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
          <div
            role="alert"
            className="flex items-center gap-2 rounded-xl border border-line bg-error-soft px-4 py-3 text-xs font-medium text-error-ink"
          >
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{errorMessage}</span>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>
    </div>
  );
}
