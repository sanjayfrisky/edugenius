"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  BookOpen,
  ClipboardCheck,
  FileText,
  Loader2,
  Paperclip,
  Send,
  Square,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import {
  Conversation,
  DifficultyLevel,
  StudyDocumentOption,
} from "@/types/study-pack";
import MarkdownContent from "@/components/MarkdownContent";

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
  isGeneratingPack: boolean;
  errorMessage: string | null;
}

const DIFFICULTIES: DifficultyLevel[] = [
  "Beginner",
  "Intermediate",
  "Advanced",
];

const SUGGESTED_PROMPTS = [
  "Explain the key concepts from my uploaded lecture in simple terms.",
  "Create 5 quick revision flashcards on the main topics.",
  "What are the most likely exam questions from this material?",
];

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
  isGeneratingPack,
  errorMessage,
}: ChatViewProps) {
  const [input, setInput] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const messages = conversation?.messages ?? [];
  const lastMessageContent = messages[messages.length - 1]?.content;

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: isSending ? "auto" : "smooth" });
  }, [messages.length, lastMessageContent, isSending]);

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
    <div className="flex h-[calc(100vh-4rem)] flex-col bg-slate-50">
      {/* Attached PDF / Study Context Banner */}
      {conversation?.contextText && (
        <div className="border-b border-indigo-100 bg-indigo-50/70 px-4 py-2.5">
          <div className="mx-auto flex max-w-3xl flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs text-indigo-800">
              <FileText className="h-4 w-4 shrink-0 text-indigo-600" />
              <span className="font-semibold">
                {conversation.attachmentName || "Study Context Attached"}
              </span>
              <span className="text-indigo-600">
                ({conversation.contextText.length.toLocaleString()} chars)
              </span>
              <button
                type="button"
                onClick={onClearAttachment}
                className="rounded p-0.5 text-indigo-500 hover:bg-indigo-100 hover:text-indigo-800"
                title="Remove attached context"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>

            <button
              type="button"
              onClick={onGenerateStudyPackFromContext}
              disabled={isGeneratingPack}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1 text-xs font-semibold text-white shadow-xs transition hover:bg-indigo-500 disabled:opacity-60"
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

      <div className="border-b border-slate-200 bg-white px-4 py-2.5">
        <div className="mx-auto flex max-w-3xl flex-wrap items-center gap-2">
          <label htmlFor="rag-study-document" className="text-xs font-semibold text-slate-600">
            Ask about a study document
          </label>
          <select
            id="rag-study-document"
            value={selectedDocumentId}
            onChange={(event) => onSelectStudyDocument(event.target.value)}
            disabled={isLoadingStudyDocuments || studyDocuments.length === 0}
            className="min-w-48 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700 outline-none focus:border-indigo-400 focus:ring-2 focus:ring-indigo-100 disabled:bg-slate-100"
          >
            <option value="">Use attached context or general chat</option>
            {studyDocuments.map((doc) => (
              <option key={doc.id} value={doc.id}>{doc.name}</option>
            ))}
          </select>
          {isLoadingStudyDocuments && (
            <span className="inline-flex items-center gap-1.5 text-xs text-slate-500">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              Loading documents...
            </span>
          )}
          {!isLoadingStudyDocuments && studyDocuments.length === 0 && (
            <span className="text-xs text-slate-500">
              No uploaded study documents found. You can still attach a PDF for this chat.
            </span>
          )}
        </div>
      </div>

      {/* Scrollable Chat Messages Area */}
      <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-6">
        <div className="mx-auto max-w-3xl space-y-5">
          {messages.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-8 text-center sm:py-14">
              <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-600 to-purple-600 text-white shadow-md">
                <Sparkles className="h-7 w-7" />
              </div>

              <h1 className="mt-5 text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
                How can I help you study today?
              </h1>
              <p className="mt-2 max-w-lg text-sm text-slate-500">
                Ask any educational question, attach a lecture PDF for grounded
                Q&A, or launch your full AI Study Guide, 20 MCQs, and Flashcard
                materials.
              </p>

              {/* Quick-access Feature Cards */}
              <div className="mt-7 grid w-full gap-3 sm:grid-cols-2">
                <button
                  type="button"
                  onClick={() => onOpenDashboardTab("generate")}
                  className="flex items-start gap-3 rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-xs transition hover:border-indigo-300 hover:shadow-sm"
                >
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
                    <Sparkles className="h-4 w-4" />
                  </div>
                  <div>
                    <p className="text-sm font-semibold text-slate-900">
                      Generate Study Guide
                    </p>
                    <p className="mt-0.5 text-xs text-slate-500">
                      Notes, 20 MCQs, 5 short Q&As, glossary & study order
                    </p>
                  </div>
                </button>

                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="flex items-start gap-3 rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-xs transition hover:border-indigo-300 hover:shadow-sm"
                >
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-purple-50 text-purple-600">
                    <Upload className="h-4 w-4" />
                  </div>
                  <div>
                    <p className="text-sm font-semibold text-slate-900">
                      Upload Lecture PDF
                    </p>
                    <p className="mt-0.5 text-xs text-slate-500">
                      Extract up to 15 pages & chat directly with your notes
                    </p>
                  </div>
                </button>

                <button
                  type="button"
                  onClick={() => onOpenDashboardTab("materials")}
                  className="flex items-start gap-3 rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-xs transition hover:border-indigo-300 hover:shadow-sm"
                >
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600">
                    <BookOpen className="h-4 w-4" />
                  </div>
                  <div>
                    <p className="text-sm font-semibold text-slate-900">
                      My Study Materials
                      {hasStudyPack && (
                        <span className="ml-2 rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-700">
                          Ready
                        </span>
                      )}
                    </p>
                    <p className="mt-0.5 text-xs text-slate-500">
                      View summaries, glossary & export PDF / CSV / TXT
                    </p>
                  </div>
                </button>

                <button
                  type="button"
                  onClick={() => onOpenDashboardTab("quiz")}
                  className="flex items-start gap-3 rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-xs transition hover:border-indigo-300 hover:shadow-sm"
                >
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-amber-50 text-amber-600">
                    <ClipboardCheck className="h-4 w-4" />
                  </div>
                  <div>
                    <p className="text-sm font-semibold text-slate-900">
                      20-MCQ Interactive Quiz
                    </p>
                    <p className="mt-0.5 text-xs text-slate-500">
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
                    className="rounded-full border border-slate-200 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-600 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg, messageIndex) => {
              const isUser = msg.role === "user";
              const isStreamingMessage = isSending && messageIndex === messages.length - 1 && !isUser;
              return (
                <div
                  key={msg.id}
                  className={`flex ${isUser ? "justify-end" : "justify-start"}`}
                >
                  <div
                    className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed sm:max-w-[78%] ${
                      isUser
                        ? "rounded-br-sm bg-indigo-600 text-white shadow-sm"
                        : "rounded-bl-sm border border-slate-200 bg-white text-slate-800 shadow-xs"
                    }`}
                  >
                    {msg.attachmentName && (
                      <div
                        className={`mb-2 inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-[11px] font-medium ${
                          isUser
                            ? "bg-white/15 text-white"
                            : "bg-indigo-50 text-indigo-700"
                        }`}
                      >
                        <FileText className="h-3.5 w-3.5" />
                        {msg.attachmentName}
                      </div>
                    )}

                    {isUser ? (
                      <div className="whitespace-pre-wrap">{msg.content}</div>
                    ) : (
                      <div className="relative">
                        {msg.content ? <MarkdownContent content={msg.content} /> : null}
                        {isStreamingMessage && (
                          msg.content
                            ? <span aria-label="Generating" className="ml-0.5 inline-block h-4 w-0.5 animate-pulse bg-indigo-500 align-middle" />
                            : <span className="inline-flex items-center gap-2 text-slate-500"><Loader2 className="h-4 w-4 animate-spin text-indigo-600" />EduGenius AI is thinking...</span>
                        )}
                      </div>
                    )}

                    {!isUser && msg.provider && (
                      <div className="mt-2 flex items-center gap-1.5 text-[11px] text-slate-400">
                        <Sparkles className="h-3 w-3 text-indigo-500" />
                        <span>EduGenius AI • {msg.provider}</span>
                      </div>
                    )}
                  </div>
                </div>
              );
            })
          )}

          {errorMessage && (
            <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-700">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{errorMessage}</span>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>
      </div>

      {/* Bottom Message Input Bar */}
      <div className="border-t border-slate-200 bg-white px-4 py-3 sm:px-6">
        <div className="mx-auto max-w-3xl space-y-2">
          {/* Difficulty Selector Bar */}
          <div className="flex items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-1.5">
              <span className="font-medium text-slate-500">Difficulty:</span>
              {DIFFICULTIES.map((level) => (
                <button
                  key={level}
                  type="button"
                  onClick={() => onChangeDifficulty(level)}
                  className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold transition ${
                    difficulty === level
                      ? "bg-indigo-600 text-white"
                      : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                  }`}
                >
                  {level}
                </button>
              ))}
            </div>
            {isUploadingPdf && (
              <span className="inline-flex items-center gap-1.5 text-indigo-600">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Extracting PDF...
              </span>
            )}
          </div>

          <form
            onSubmit={handleSubmit}
            className="flex items-end gap-2 rounded-2xl border border-slate-200 bg-slate-50/70 p-2 shadow-xs focus-within:border-indigo-400 focus-within:bg-white focus-within:ring-2 focus-within:ring-indigo-100"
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
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-slate-500 transition hover:bg-slate-200/70 hover:text-indigo-600 disabled:opacity-50"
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
              className="max-h-40 min-h-[36px] flex-1 resize-none bg-transparent py-1.5 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none"
            />

            {isSending ? (
              <button
                type="button"
                onClick={onStopGeneration}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-rose-600 text-white shadow-xs transition hover:bg-rose-500"
                aria-label="Stop generation"
                title="Stop generating"
              >
                <Square className="h-3.5 w-3.5 fill-current" />
              </button>
            ) : (
              <button
                type="submit"
                disabled={!input.trim()}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-xs transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-40"
                aria-label="Send message"
              >
                <Send className="h-4 w-4" />
              </button>
            )}
          </form>
        </div>
      </div>
    </div>
  );
}
