"use client";

import { RefObject, useRef, useState } from "react";
import { Loader2, Paperclip, Send, Square } from "lucide-react";
import { DifficultyLevel } from "@/types/study-pack";

interface ChatInputProps {
  difficulty: DifficultyLevel;
  onChangeDifficulty: (level: DifficultyLevel) => void;
  onSendMessage: (text: string) => Promise<void>;
  onStopGeneration: () => void;
  onAttachPdf: (file: File) => Promise<void>;
  isSending: boolean;
  isUploadingPdf: boolean;
  fileInputRef?: RefObject<HTMLInputElement | null>;
}

const DIFFICULTIES: DifficultyLevel[] = [
  "Beginner",
  "Intermediate",
  "Advanced",
];

const MAX_TEXTAREA_HEIGHT_PX = 144; // ~6 rows

export default function ChatInput({
  difficulty,
  onChangeDifficulty,
  onSendMessage,
  onStopGeneration,
  onAttachPdf,
  isSending,
  isUploadingPdf,
  fileInputRef: externalFileInputRef,
}: ChatInputProps) {
  const [input, setInput] = useState("");
  const internalFileInputRef = useRef<HTMLInputElement>(null);
  const fileInputRef = externalFileInputRef ?? internalFileInputRef;
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const handleSubmit = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || isSending) return;
    setInput("");
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
    }
    await onSendMessage(trimmed);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleTextareaChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setInput(e.target.value);
    const el = e.target;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, MAX_TEXTAREA_HEIGHT_PX)}px`;
  };

  const handleFileSelected = async (
    e: React.ChangeEvent<HTMLInputElement>
  ) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    await onAttachPdf(file);
  };

  return (
    <div className="shrink-0 px-6 pb-4 pt-2 sm:px-8">
      <div className="mx-auto max-w-[1100px]">
        <form
          onSubmit={handleSubmit}
          className="rounded-2xl border border-line bg-card p-3 shadow-[var(--card-shadow)] transition duration-150 focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/15"
        >
          {/* Top bar: Segmented difficulty selector + upload status */}
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2 border-b border-line pb-2">
            <div
              role="radiogroup"
              aria-label="Explanation difficulty"
              className="inline-flex items-center gap-1 rounded-lg bg-secondary p-0.5"
            >
              {DIFFICULTIES.map((level) => {
                const selected = difficulty === level;
                return (
                  <button
                    key={level}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    onClick={() => onChangeDifficulty(level)}
                    className={`rounded-md px-2.5 py-1 text-xs font-semibold transition duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                      selected
                        ? "bg-accent text-on-primary shadow-xs"
                        : "text-muted hover:text-ink"
                    }`}
                  >
                    {level}
                  </button>
                );
              })}
            </div>

            {isUploadingPdf && (
              <span className="inline-flex items-center gap-1.5 text-xs font-medium text-accent-ink">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Uploading &amp; extracting PDF...
              </span>
            )}
          </div>

          {/* Input row: Attach PDF + Auto-growing textarea + Send/Stop */}
          <div className="flex items-end gap-2">
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,application/pdf"
              onChange={handleFileSelected}
              className="hidden"
            />

            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={isUploadingPdf || isSending}
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-muted transition duration-150 hover:bg-secondary hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:opacity-50"
              title="Attach lecture PDF"
              aria-label="Attach PDF"
            >
              {isUploadingPdf ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Paperclip className="h-4 w-4" />
              )}
            </button>

            <textarea
              ref={textareaRef}
              rows={1}
              value={input}
              onChange={handleTextareaChange}
              onKeyDown={handleKeyDown}
              placeholder="Ask a study question or attach a lecture PDF..."
              aria-label="Chat message"
              className="max-h-[144px] min-h-[36px] min-w-0 flex-1 resize-none bg-transparent py-1.5 text-sm leading-relaxed text-ink placeholder:text-muted focus:outline-none"
            />

            {isSending ? (
              <button
                type="button"
                onClick={onStopGeneration}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-error-soft text-error-ink shadow-xs transition duration-150 hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                aria-label="Stop generation"
                title="Stop generating"
              >
                <Square className="h-3.5 w-3.5 fill-current" />
              </button>
            ) : (
              <button
                type="submit"
                disabled={!input.trim()}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-accent text-on-primary shadow-xs transition duration-150 hover:bg-accent-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:cursor-not-allowed disabled:opacity-40"
                aria-label="Send message"
              >
                <Send className="h-4 w-4" />
              </button>
            )}
          </div>
        </form>
      </div>
    </div>
  );
}
