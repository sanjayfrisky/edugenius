"use client";

import { useState } from "react";
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  RotateCcw,
  Sparkles,
  XCircle,
} from "lucide-react";
import { MCQItem } from "@/types/study-pack";

interface QuizViewProps {
  mcqs: MCQItem[];
  title?: string;
  onGoToGenerate: () => void;
}

export default function QuizView({
  mcqs,
  title,
  onGoToGenerate,
}: QuizViewProps) {
  const [selectedAnswers, setSelectedAnswers] = useState<
    Record<number, string>
  >({});
  const [submitted, setSubmitted] = useState(false);
  const [viewMode, setViewMode] = useState<"all" | "single">("all");
  const [currentIndex, setCurrentIndex] = useState(0);

  if (!mcqs || mcqs.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center shadow-sm">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600">
          <ClipboardCheck className="h-7 w-7" />
        </div>
        <h3 className="mt-4 text-lg font-semibold text-slate-900">
          No Quiz Available Yet
        </h3>
        <p className="mx-auto mt-1.5 max-w-md text-sm text-slate-500">
          Generate a study guide first to unlock the 20-question interactive MCQ
          quiz with instant scoring and explanations.
        </p>
        <button
          type="button"
          onClick={onGoToGenerate}
          className="mt-6 inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
        >
          <Sparkles className="h-4 w-4" />
          Generate Study Guide
        </button>
      </div>
    );
  }

  const answeredCount = Object.keys(selectedAnswers).length;
  const score = mcqs.reduce((acc, q, idx) => {
    return selectedAnswers[idx] === q.answer ? acc + 1 : acc;
  }, 0);
  const percentage = ((score / mcqs.length) * 100).toFixed(1);

  const handleSelectOption = (questionIndex: number, optionKey: string) => {
    if (submitted) return;
    setSelectedAnswers((prev) => ({
      ...prev,
      [questionIndex]: optionKey,
    }));
  };

  const handleReset = () => {
    setSelectedAnswers({});
    setSubmitted(false);
    setCurrentIndex(0);
  };

  const renderQuestionCard = (question: MCQItem, index: number) => {
    const selected = selectedAnswers[index];
    const isCorrect = selected === question.answer;

    return (
      <div
        key={index}
        className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        <div className="flex items-start justify-between gap-4">
          <span className="rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-700">
            Question {index + 1} of {mcqs.length}
          </span>
          {submitted && (
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${
                isCorrect
                  ? "bg-emerald-50 text-emerald-700"
                  : "bg-rose-50 text-rose-700"
              }`}
            >
              {isCorrect ? (
                <>
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Correct
                </>
              ) : (
                <>
                  <XCircle className="h-3.5 w-3.5" />
                  Incorrect (Answer: {question.answer})
                </>
              )}
            </span>
          )}
        </div>

        <h3 className="mt-3 text-base font-semibold text-slate-900">
          {question.question}
        </h3>

        <div className="mt-4 space-y-2.5">
          {Object.entries(question.options).map(([key, value]) => {
            const isSelected = selected === key;
            const isAnswerKey = question.answer === key;

            let optionClasses =
              "border-slate-200 bg-white text-slate-800 hover:border-indigo-300 hover:bg-indigo-50/40";

            if (!submitted && isSelected) {
              optionClasses =
                "border-indigo-600 bg-indigo-50 text-indigo-950 ring-2 ring-indigo-600/20";
            } else if (submitted) {
              if (isAnswerKey) {
                optionClasses =
                  "border-emerald-500 bg-emerald-50 text-emerald-950";
              } else if (isSelected && !isAnswerKey) {
                optionClasses = "border-rose-400 bg-rose-50 text-rose-950";
              } else {
                optionClasses = "border-slate-200 bg-slate-50/60 text-slate-500";
              }
            }

            return (
              <button
                key={key}
                type="button"
                disabled={submitted}
                onClick={() => handleSelectOption(index, key)}
                className={`flex w-full items-center gap-3 rounded-xl border px-4 py-3 text-left text-sm transition-all ${optionClasses}`}
              >
                <span
                  className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-xs font-bold ${
                    isSelected
                      ? "bg-indigo-600 text-white"
                      : "bg-slate-100 text-slate-700"
                  }`}
                >
                  {key}
                </span>
                <span>{value}</span>
              </button>
            );
          })}
        </div>

        {submitted && (
          <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm text-slate-700">
            <span className="font-semibold text-slate-900">Explanation: </span>
            {question.explanation}
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="space-y-6">
      {/* Quiz Header */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-xl font-bold text-slate-900">
              Practice MCQ Quiz
            </h2>
            <p className="mt-0.5 text-sm text-slate-500">
              {title ? `${title} • ` : ""}
              {answeredCount} of {mcqs.length} answered
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="inline-flex rounded-xl bg-slate-100 p-1">
              <button
                type="button"
                onClick={() => setViewMode("all")}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                  viewMode === "all"
                    ? "bg-white text-slate-900 shadow-sm"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                All Questions
              </button>
              <button
                type="button"
                onClick={() => setViewMode("single")}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                  viewMode === "single"
                    ? "bg-white text-slate-900 shadow-sm"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                One at a Time
              </button>
            </div>

            {submitted && (
              <button
                type="button"
                onClick={handleReset}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Try Again
              </button>
            )}
          </div>
        </div>

        {submitted && (
          <div className="mt-5 rounded-xl border border-emerald-200 bg-emerald-50 p-4">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-center gap-2.5">
                <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                <span className="text-base font-semibold text-emerald-900">
                  Your Score: {score} / {mcqs.length} ({percentage}%)
                </span>
              </div>
              <span className="text-xs font-medium text-emerald-700">
                Review each question below for detailed explanations
              </span>
            </div>
          </div>
        )}
      </div>

      {/* Question List or Single Question */}
      {viewMode === "all" ? (
        <div className="space-y-4">
          {mcqs.map((q, idx) => renderQuestionCard(q, idx))}
        </div>
      ) : (
        <div className="space-y-4">
          {renderQuestionCard(mcqs[currentIndex], currentIndex)}
          <div className="flex items-center justify-between">
            <button
              type="button"
              disabled={currentIndex === 0}
              onClick={() => setCurrentIndex((prev) => Math.max(0, prev - 1))}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
            >
              <ChevronLeft className="h-4 w-4" />
              Previous
            </button>
            <span className="text-sm font-medium text-slate-500">
              {currentIndex + 1} / {mcqs.length}
            </span>
            <button
              type="button"
              disabled={currentIndex === mcqs.length - 1}
              onClick={() =>
                setCurrentIndex((prev) => Math.min(mcqs.length - 1, prev + 1))
              }
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
            >
              Next
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}

      {/* Submit Bar */}
      {!submitted && (
        <div className="flex justify-end">
          <button
            type="button"
            onClick={() => setSubmitted(true)}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-6 py-3 text-sm font-semibold text-white shadow-sm hover:bg-indigo-700"
          >
            <ClipboardCheck className="h-4 w-4" />
            Submit Quiz
          </button>
        </div>
      )}
    </div>
  );
}
