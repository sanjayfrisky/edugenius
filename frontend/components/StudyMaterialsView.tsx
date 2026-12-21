"use client";

import { useState } from "react";
import {
  AlertCircle,
  BookOpen,
  ClipboardCheck,
  Download,
  FileSpreadsheet,
  FileText,
  HelpCircle,
  ListOrdered,
  Loader2,
  Sparkles,
} from "lucide-react";
import {
  exportMcqsCsv,
  exportShortAnswersTxt,
  exportStudyGuidePdf,
} from "@/lib/api";
import { EmptyState } from "@/components/LoadingIndicator";
import { SavedStudySession } from "@/types/study-pack";

interface StudyMaterialsViewProps {
  sessions: SavedStudySession[];
  activeSession: SavedStudySession | null;
  onSelectSession: (id: string) => void;
  onStartQuiz: () => void;
  onGoToGenerate: () => void;
}

export default function StudyMaterialsView({
  sessions,
  activeSession,
  onSelectSession,
  onStartQuiz,
  onGoToGenerate,
}: StudyMaterialsViewProps) {
  const [downloading, setDownloading] = useState<"pdf" | "csv" | "txt" | null>(
    null
  );
  const [exportError, setExportError] = useState<string | null>(null);

  if (!activeSession) {
    return (
      <EmptyState
        icon={BookOpen}
        title="No Study Materials Yet"
        description="Upload a lecture PDF or paste your syllabus to generate summary notes, 20 interactive MCQs, short-answer questions, and a glossary."
        action={
          <button
            type="button"
            onClick={onGoToGenerate}
            className="inline-flex items-center gap-2 rounded-xl bg-accent px-5 py-2.5 text-sm font-semibold text-white shadow-xs transition hover:bg-accent-hover"
          >
            <Sparkles className="h-4 w-4" />
            Generate Study Guide
          </button>
        }
      />
    );
  }

  const { studyPack, provider, agentProviders, difficulty, title } = activeSession;

  const handleExport = async (type: "pdf" | "csv" | "txt") => {
    setDownloading(type);
    setExportError(null);
    try {
      if (type === "pdf") {
        await exportStudyGuidePdf(studyPack);
      } else if (type === "csv") {
        await exportMcqsCsv(studyPack);
      } else {
        await exportShortAnswersTxt(studyPack);
      }
    } catch (error) {
      setExportError(
        error instanceof Error ? error.message : "Export failed."
      );
    } finally {
      setDownloading(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header & Session Switcher */}
      <div className="saas-card p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-full bg-lavender-soft px-2.5 py-0.5 text-xs font-medium text-lavender-ink">
                {difficulty}
              </span>
              {agentProviders?.summary_agent && agentProviders?.question_agent ? (
                <>
                  <span className="rounded-full bg-success-soft px-2.5 py-0.5 text-xs font-medium text-success-ink">
                    Summary Agent: {agentProviders.summary_agent}
                  </span>
                  <span className="rounded-full border border-line bg-secondary px-2.5 py-0.5 text-xs font-medium text-ink">
                    Question Agent: {agentProviders.question_agent}
                  </span>
                </>
              ) : (
                <span className="rounded-full bg-success-soft px-2.5 py-0.5 text-xs font-medium text-success-ink">
                  Generated via {provider}
                </span>
              )}
            </div>
            <h2 className="mt-2 text-xl font-bold text-ink">{title}</h2>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {sessions.length > 1 && (
              <select
                value={activeSession.id}
                onChange={(e) => onSelectSession(e.target.value)}
                className="max-w-full rounded-xl border border-line bg-main px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                aria-label="Select saved study guide"
              >
                {sessions.map((session) => (
                  <option key={session.id} value={session.id}>
                    {session.title} ({session.difficulty})
                  </option>
                ))}
              </select>
            )}

            <button
              type="button"
              onClick={onStartQuiz}
              className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white hover:bg-accent-hover"
            >
              <ClipboardCheck className="h-4 w-4" />
              Take Interactive Quiz ({studyPack.mcqs.length} MCQs)
            </button>
          </div>
        </div>
      </div>

      {/* Export Section */}
      <div className="saas-card p-6">
        <h3 className="text-base font-semibold text-ink">
          Export Study Materials
        </h3>
        <p className="mt-1 text-sm text-muted">
          Download your generated study guide, MCQs, or short-answer questions.
        </p>

        {exportError && (
          <div className="mt-3 flex items-center gap-2 rounded-xl border border-line bg-error-soft p-3 text-sm text-error-ink">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{exportError}</span>
          </div>
        )}

        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          <button
            type="button"
            onClick={() => handleExport("pdf")}
            disabled={downloading !== null}
            className="inline-flex items-center justify-center gap-2 rounded-xl border border-line bg-main px-4 py-3 text-sm font-medium text-ink transition-colors hover:bg-secondary disabled:opacity-50"
          >
            {downloading === "pdf" ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Download className="h-4 w-4 text-accent-ink" />
            )}
            Download Study Guide (PDF)
          </button>

          <button
            type="button"
            onClick={() => handleExport("csv")}
            disabled={downloading !== null}
            className="inline-flex items-center justify-center gap-2 rounded-xl border border-line bg-main px-4 py-3 text-sm font-medium text-ink transition-colors hover:bg-secondary disabled:opacity-50"
          >
            {downloading === "csv" ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <FileSpreadsheet className="h-4 w-4 text-success-ink" />
            )}
            Download MCQs (CSV)
          </button>

          <button
            type="button"
            onClick={() => handleExport("txt")}
            disabled={downloading !== null}
            className="inline-flex items-center justify-center gap-2 rounded-xl border border-line bg-main px-4 py-3 text-sm font-medium text-ink transition-colors hover:bg-secondary disabled:opacity-50"
          >
            {downloading === "txt" ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <FileText className="h-4 w-4 text-accent-ink" />
            )}
            Download Short Answers (TXT)
          </button>
        </div>
      </div>

      {/* 1. Summary Notes */}
      <section className="saas-card p-6">
        <div className="flex items-center gap-2.5">
          <BookOpen className="h-5 w-5 text-accent-ink" />
          <h3 className="text-lg font-semibold text-ink">
            1. Summary Notes
          </h3>
        </div>

        {studyPack.sections && studyPack.sections.length > 0 && (
          <div className="mt-4 space-y-4">
            {studyPack.sections.map((section, sIdx) => (
              <div
                key={sIdx}
                className="rounded-xl border border-line bg-main p-4"
              >
                <h4 className="text-base font-semibold text-ink">
                  {section.heading}
                </h4>
                {section.overview && (
                  <p className="mt-1 text-sm text-muted">
                    {section.overview}
                  </p>
                )}
                {section.subheadings && section.subheadings.length > 0 && (
                  <div className="mt-3 space-y-3">
                    {section.subheadings.map((sub, subIdx) => (
                      <div key={subIdx} className="pl-2">
                        <h5 className="text-sm font-semibold text-accent-ink">
                          {sub.title}
                        </h5>
                        <ul className="mt-1.5 space-y-1">
                          {sub.points.map((pt, pIdx) => (
                            <li
                              key={pIdx}
                              className="flex items-start gap-2.5 text-sm text-ink"
                            >
                              <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-accent" />
                              <span>{pt}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        <ul className="mt-4 space-y-2.5">
          {studyPack.summary.map((point, index) => (
            <li
              key={index}
              className="flex items-start gap-3 rounded-xl border border-line bg-main px-4 py-3 text-sm text-ink"
            >
              <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-accent" />
              <span>{point}</span>
            </li>
          ))}
        </ul>
      </section>

      {/* 2. Short-Answer Questions */}
      <section className="saas-card p-6">
        <div className="flex items-center gap-2.5">
          <HelpCircle className="h-5 w-5 text-accent-ink" />
          <h3 className="text-lg font-semibold text-ink">
            2. Short-Answer Questions ({studyPack.short_questions.length})
          </h3>
        </div>
        <div className="mt-4 space-y-4">
          {studyPack.short_questions.map((item, index) => (
            <div
              key={index}
              className="rounded-xl border border-line bg-main p-4"
            >
              <p className="text-sm font-semibold text-ink">
                Q{index + 1}. {item.question}
              </p>
              <p className="mt-2 text-sm text-muted">
                <span className="font-semibold text-accent-ink">
                  Model Answer:{" "}
                </span>
                {item.answer}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* 3. Key Terms Glossary & 4. Suggested Study Order */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="saas-card p-6">
          <h3 className="text-lg font-semibold text-ink">
            3. Key Terms Glossary ({studyPack.glossary.length})
          </h3>
          <dl className="mt-4 space-y-3">
            {studyPack.glossary.map((item, index) => (
              <div
                key={index}
                className="rounded-xl border border-line bg-main p-3.5"
              >
                <dt className="text-sm font-semibold text-ink">
                  {item.term}
                </dt>
                <dd className="mt-1 text-sm text-muted">
                  {item.definition}
                </dd>
              </div>
            ))}
          </dl>
        </section>

        <section className="saas-card p-6">
          <div className="flex items-center gap-2.5">
            <ListOrdered className="h-5 w-5 text-accent-ink" />
            <h3 className="text-lg font-semibold text-ink">
              4. Suggested Study Order
            </h3>
          </div>
          <ol className="mt-4 space-y-3">
            {studyPack.study_order.map((topic, index) => (
              <li
                key={index}
                className="flex items-start gap-3 rounded-xl border border-line bg-main p-3.5 text-sm text-ink"
              >
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-accent text-xs font-semibold text-white">
                  {index + 1}
                </span>
                <span className="pt-0.5">{topic}</span>
              </li>
            ))}
          </ol>
        </section>
      </div>
    </div>
  );
}
