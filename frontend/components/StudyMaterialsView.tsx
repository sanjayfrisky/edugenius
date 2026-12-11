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
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center shadow-sm">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600">
          <BookOpen className="h-7 w-7" />
        </div>
        <h3 className="mt-4 text-lg font-semibold text-slate-900">
          No Study Materials Yet
        </h3>
        <p className="mx-auto mt-1.5 max-w-md text-sm text-slate-500">
          Upload a lecture PDF or paste your syllabus to generate summary notes,
          20 interactive MCQs, short-answer questions, and a glossary.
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
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-700">
                {difficulty}
              </span>
              {agentProviders?.summary_agent && agentProviders?.question_agent ? (
                <>
                  <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700">
                    Summary Agent: {agentProviders.summary_agent}
                  </span>
                  <span className="rounded-full bg-sky-50 px-2.5 py-0.5 text-xs font-medium text-sky-700">
                    Question Agent: {agentProviders.question_agent}
                  </span>
                </>
              ) : (
                <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700">
                  Generated via {provider}
                </span>
              )}
            </div>
            <h2 className="mt-2 text-xl font-bold text-slate-900">{title}</h2>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {sessions.length > 1 && (
              <select
                value={activeSession.id}
                onChange={(e) => onSelectSession(e.target.value)}
                className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 focus:border-indigo-500 focus:outline-none"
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
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
            >
              <ClipboardCheck className="h-4 w-4" />
              Take Interactive Quiz ({studyPack.mcqs.length} MCQs)
            </button>
          </div>
        </div>
      </div>

      {/* Export Section */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h3 className="text-base font-semibold text-slate-900">
          Export Study Materials
        </h3>
        <p className="mt-1 text-sm text-slate-500">
          Download your generated study guide, MCQs, or short-answer questions.
        </p>

        {exportError && (
          <div className="mt-3 flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">
            <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
            <span>{exportError}</span>
          </div>
        )}

        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          <button
            type="button"
            onClick={() => handleExport("pdf")}
            disabled={downloading !== null}
            className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm font-medium text-slate-800 transition-colors hover:bg-slate-100 disabled:opacity-50"
          >
            {downloading === "pdf" ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Download className="h-4 w-4 text-rose-600" />
            )}
            Download Study Guide (PDF)
          </button>

          <button
            type="button"
            onClick={() => handleExport("csv")}
            disabled={downloading !== null}
            className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm font-medium text-slate-800 transition-colors hover:bg-slate-100 disabled:opacity-50"
          >
            {downloading === "csv" ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <FileSpreadsheet className="h-4 w-4 text-emerald-600" />
            )}
            Download MCQs (CSV)
          </button>

          <button
            type="button"
            onClick={() => handleExport("txt")}
            disabled={downloading !== null}
            className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm font-medium text-slate-800 transition-colors hover:bg-slate-100 disabled:opacity-50"
          >
            {downloading === "txt" ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <FileText className="h-4 w-4 text-indigo-600" />
            )}
            Download Short Answers (TXT)
          </button>
        </div>
      </div>

      {/* 1. Summary Notes */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-2.5">
          <BookOpen className="h-5 w-5 text-indigo-600" />
          <h3 className="text-lg font-semibold text-slate-900">
            1. Summary Notes
          </h3>
        </div>

        {studyPack.sections && studyPack.sections.length > 0 && (
          <div className="mt-4 space-y-4">
            {studyPack.sections.map((section, sIdx) => (
              <div
                key={sIdx}
                className="rounded-xl border border-slate-200 bg-slate-50/70 p-4"
              >
                <h4 className="text-base font-semibold text-slate-900">
                  {section.heading}
                </h4>
                {section.overview && (
                  <p className="mt-1 text-sm text-slate-600">
                    {section.overview}
                  </p>
                )}
                {section.subheadings && section.subheadings.length > 0 && (
                  <div className="mt-3 space-y-3">
                    {section.subheadings.map((sub, subIdx) => (
                      <div key={subIdx} className="pl-2">
                        <h5 className="text-sm font-semibold text-indigo-900">
                          {sub.title}
                        </h5>
                        <ul className="mt-1.5 space-y-1">
                          {sub.points.map((pt, pIdx) => (
                            <li
                              key={pIdx}
                              className="flex items-start gap-2.5 text-sm text-slate-700"
                            >
                              <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-indigo-500" />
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
              className="flex items-start gap-3 rounded-xl bg-slate-50 px-4 py-3 text-sm text-slate-700"
            >
              <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-indigo-500" />
              <span>{point}</span>
            </li>
          ))}
        </ul>
      </section>

      {/* 2. Short-Answer Questions */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-2.5">
          <HelpCircle className="h-5 w-5 text-indigo-600" />
          <h3 className="text-lg font-semibold text-slate-900">
            2. Short-Answer Questions ({studyPack.short_questions.length})
          </h3>
        </div>
        <div className="mt-4 space-y-4">
          {studyPack.short_questions.map((item, index) => (
            <div
              key={index}
              className="rounded-xl border border-slate-200 bg-slate-50/60 p-4"
            >
              <p className="text-sm font-semibold text-slate-900">
                Q{index + 1}. {item.question}
              </p>
              <p className="mt-2 text-sm text-slate-700">
                <span className="font-semibold text-indigo-700">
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
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h3 className="text-lg font-semibold text-slate-900">
            3. Key Terms Glossary ({studyPack.glossary.length})
          </h3>
          <dl className="mt-4 space-y-3">
            {studyPack.glossary.map((item, index) => (
              <div
                key={index}
                className="rounded-xl border border-slate-100 bg-slate-50 p-3.5"
              >
                <dt className="text-sm font-semibold text-slate-900">
                  {item.term}
                </dt>
                <dd className="mt-1 text-sm text-slate-600">
                  {item.definition}
                </dd>
              </div>
            ))}
          </dl>
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center gap-2.5">
            <ListOrdered className="h-5 w-5 text-indigo-600" />
            <h3 className="text-lg font-semibold text-slate-900">
              4. Suggested Study Order
            </h3>
          </div>
          <ol className="mt-4 space-y-3">
            {studyPack.study_order.map((topic, index) => (
              <li
                key={index}
                className="flex items-start gap-3 rounded-xl border border-slate-100 bg-slate-50 p-3.5 text-sm text-slate-700"
              >
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-xs font-semibold text-white">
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
