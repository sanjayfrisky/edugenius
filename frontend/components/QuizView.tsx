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
import { EmptyState } from "@/components/LoadingIndicator";
import { MCQItem } from "@/types/study-pack";

interface QuizSubmissionSummary {
  answeredCount: number;
  score: number;
  total: number;
  percentage: number;
  weakTopics: string[];
  strongTopics: string[];
}

interface QuizViewProps {
  mcqs: MCQItem[];
  title?: string;
  onGoToGenerate: () => void;
  onQuizSubmitted?: (summary: QuizSubmissionSummary) => void;
}

export default function QuizView({
  mcqs,
  title,
  onGoToGenerate,
  onQuizSubmitted,
}: QuizViewProps) {
  const [selectedAnswers, setSelectedAnswers] = useState<
    Record<number, string>
  >({});
  const [submitted, setSubmitted] = useState(false);
  const [viewMode, setViewMode] = useState<"all" | "single">("all");
  const [currentIndex, setCurrentIndex] = useState(0);

  if (!mcqs || mcqs.length === 0) {
    return (
      <EmptyState
        icon={ClipboardCheck}
        title="No Quiz Available Yet"
        description="Generate a study guide first to unlock the 20-question interactive MCQ quiz with instant scoring and explanations."
        action={
          <button
            type="button"
            onClick={onGoToGenerate}
            className="inline-flex items-center gap-2 rounded-xl bg-accent px-5 py-2.5 text-sm font-semibold text-on-primary shadow-xs transition hover:bg-accent-hover"
          >
            <Sparkles className="h-4 w-4" />
            Generate Study Guide
          </button>
        }
      />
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
        className="saas-card p-5 sm:p-6"
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <span className="rounded-lg bg-secondary px-2.5 py-1 text-xs font-semibold text-ink">
            Question {index + 1} of {mcqs.length}
          </span>
          {submitted && (
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${
                isCorrect
                  ? "bg-success-soft text-success-ink"
                  : "bg-error-soft text-error-ink"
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

        <h3 className="mt-3 text-base font-semibold text-ink">
          {question.question}
        </h3>

        <div className="mt-4 space-y-2.5">
          {Object.entries(question.options).map(([key, value]) => {
            const isSelected = selected === key;
            const isAnswerKey = question.answer === key;

            let optionClasses =
              "border-line bg-card text-ink hover:border-line-strong hover:bg-secondary/60";

            if (!submitted && isSelected) {
              optionClasses =
                "border-accent bg-success-soft/60 text-ink ring-2 ring-accent/20";
            } else if (submitted) {
              if (isAnswerKey) {
                optionClasses =
                  "border-accent bg-success-soft text-success-ink";
              } else if (isSelected && !isAnswerKey) {
                optionClasses = "border-line-strong bg-error-soft text-error-ink";
              } else {
                optionClasses =
                  "border-line bg-main text-muted";
              }
            }

            return (
              <button
                key={key}
                type="button"
                disabled={submitted}
                onClick={() => handleSelectOption(index, key)}
                className={`flex w-full items-start gap-3 rounded-xl border px-3.5 py-3 text-left text-sm transition-all sm:items-center sm:px-4 ${optionClasses}`}
              >
                <span
                  className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-xs font-bold ${
                    isSelected
                      ? "bg-accent text-white"
                      : "bg-secondary text-ink"
                  }`}
                >
                  {key}
                </span>
                <span className="min-w-0 break-words">{value}</span>
              </button>
            );
          })}
        </div>

        {submitted && (
          <div className="mt-4 rounded-xl border border-line bg-main p-4 text-sm text-muted">
            <span className="font-semibold text-ink">Explanation: </span>
            {question.explanation}
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="space-y-6">
      {/* Quiz Header */}
      <div className="saas-card p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-xl font-bold text-ink">
              Practice MCQ Quiz
            </h2>
            <p className="mt-0.5 text-sm text-muted">
              {title ? `${title} • ` : ""}
              {answeredCount} of {mcqs.length} answered
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="inline-flex rounded-xl bg-secondary p-1">
              <button
                type="button"
                onClick={() => setViewMode("all")}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                  viewMode === "all"
                    ? "bg-card text-ink shadow-xs"
                    : "text-muted hover:text-ink"
                }`}
              >
                All Questions
              </button>
              <button
                type="button"
                onClick={() => setViewMode("single")}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                  viewMode === "single"
                    ? "bg-card text-ink shadow-xs"
                    : "text-muted hover:text-ink"
                }`}
              >
                One at a Time
              </button>
            </div>

            {submitted && (
              <button
                type="button"
                onClick={handleReset}
                className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-card px-3.5 py-2 text-xs font-semibold text-ink hover:bg-secondary"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Try Again
              </button>
            )}
          </div>
        </div>

        {submitted && (
          <div className="mt-5 rounded-xl border border-line bg-success-soft p-4">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-center gap-2.5">
                <CheckCircle2 className="h-5 w-5 text-success-ink" />
                <span className="text-base font-semibold text-success-ink">
                  Your Score: {score} / {mcqs.length} ({percentage}%)
                </span>
              </div>
              <span className="text-xs font-medium text-success-ink">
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
              className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-card px-4 py-2 text-sm font-medium text-ink hover:bg-secondary disabled:opacity-40"
            >
              <ChevronLeft className="h-4 w-4" />
              Previous
            </button>
            <span className="text-sm font-medium text-muted">
              {currentIndex + 1} / {mcqs.length}
            </span>
            <button
              type="button"
              disabled={currentIndex === mcqs.length - 1}
              onClick={() =>
                setCurrentIndex((prev) => Math.min(mcqs.length - 1, prev + 1))
              }
              className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-card px-4 py-2 text-sm font-medium text-ink hover:bg-secondary disabled:opacity-40"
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
            onClick={() => {
              setSubmitted(true);
              const weakTopics: string[] = [];
              const strongTopics: string[] = [];
              mcqs.forEach((q, idx) => {
                const label = q.question.replace(/\s+/g, " ").trim().slice(0, 64);
                if (selectedAnswers[idx] === q.answer) {
                  if (strongTopics.length < 3) strongTopics.push(label);
                } else {
                  if (weakTopics.length < 3) weakTopics.push(label);
                }
              });
              onQuizSubmitted?.({
                answeredCount: answeredCount || mcqs.length,
                score,
                total: mcqs.length,
                percentage: Number(percentage),
                weakTopics,
                strongTopics,
              });
            }}
            className="inline-flex items-center gap-2 rounded-xl bg-accent px-6 py-3 text-sm font-semibold text-on-primary shadow-xs hover:bg-accent-hover"
          >
            <ClipboardCheck className="h-4 w-4" />
            Submit Quiz
          </button>
        </div>
      )}
    </div>
  );
}
