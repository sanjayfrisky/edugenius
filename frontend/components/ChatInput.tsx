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
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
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
    <div className="border-t border-line bg-card px-3 py-3 sm:px-6">
      <div className="mx-auto max-w-3xl space-y-2">
        {/* Difficulty Selector Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="font-medium text-muted">Difficulty:</span>
            {DIFFICULTIES.map((level) => (
              <button
                key={level}
                type="button"
                onClick={() => onChangeDifficulty(level)}
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold transition ${
                  difficulty === level
                    ? "bg-accent text-white shadow-xs"
                    : "bg-secondary text-muted hover:text-ink"
                }`}
              >
                {level}
              </button>
            ))}
          </div>
          {isUploadingPdf && (
            <span className="inline-flex items-center gap-1.5 text-accent-ink">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              Extracting PDF...
            </span>
          )}
        </div>

        <form
          onSubmit={handleSubmit}
          className="flex w-full items-end gap-2 rounded-2xl border border-line bg-main p-2 shadow-xs transition focus-within:border-accent focus-within:bg-card focus-within:ring-2 focus-within:ring-accent/15"
        >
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
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-muted transition hover:bg-secondary hover:text-ink disabled:opacity-50"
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
            className="max-h-40 min-h-[36px] min-w-0 flex-1 resize-none bg-transparent py-1.5 text-sm text-ink placeholder:text-muted focus:outline-none"
          />

          {isSending ? (
            <button
              type="button"
              onClick={onStopGeneration}
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-error-soft text-error-ink shadow-xs transition hover:opacity-90"
              aria-label="Stop generation"
              title="Stop generating"
            >
              <Square className="h-3.5 w-3.5 fill-current" />
            </button>
          ) : (
            <button
              type="submit"
              disabled={!input.trim()}
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-accent text-white shadow-xs transition hover:bg-accent-hover disabled:cursor-not-allowed disabled:opacity-40"
              aria-label="Send message"
            >
              <Send className="h-4 w-4" />
            </button>
          )}
        </form>
      </div>
    </div>
  );
}
