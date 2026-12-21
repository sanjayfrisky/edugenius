"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FileText,
  Loader2,
  Sparkles,
  Square,
  Upload,
} from "lucide-react";
import {
  AIStreamEvent,
  formatSafeProviderError,
  generateStudyPackApi,
  uploadPdfFile,
  waitForIngestionJob,
} from "@/lib/api";
import { AgentProviders, DifficultyLevel, StudyPack } from "@/types/study-pack";

interface InputSectionProps {
  onStudyPackGenerated: (
    studyPack: StudyPack,
    provider: string,
    difficulty: DifficultyLevel,
    title: string,
    agentProviders?: AgentProviders
  ) => void;
}

const DIFFICULTIES: {
  level: DifficultyLevel;
  description: string;
}[] = [
  {
    level: "Beginner",
    description: "Clear, foundational explanations and core concepts",
  },
  {
    level: "Intermediate",
    description: "Balanced depth with applied terminology",
  },
  {
    level: "Advanced",
    description: "Rigorous analysis and nuanced exam-level questions",
  },
];

export default function InputSection({
  onStudyPackGenerated,
}: InputSectionProps) {
  const [inputMode, setInputMode] = useState<"pdf" | "text">("pdf");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [extractedText, setExtractedText] = useState("");
  const [syllabusText, setSyllabusText] = useState("");
  const [difficulty, setDifficulty] = useState<DifficultyLevel>("Beginner");
  const [showExtractedPreview, setShowExtractedPreview] = useState(false);

  const [isExtracting, setIsExtracting] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [streamingAgent, setStreamingAgent] = useState("");
  const [streamingPreview, setStreamingPreview] = useState("");
  const generationControllerRef = useRef<AbortController | null>(null);
  const streamPreviewRef = useRef<HTMLPreElement>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const activeLectureText =
    inputMode === "pdf" ? extractedText : syllabusText.trim();

  useEffect(() => {
    if (isGenerating) streamPreviewRef.current?.scrollTo({ top: streamPreviewRef.current.scrollHeight });
  }, [streamingPreview, isGenerating]);

  const handleFileChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0] ?? null;
    setSelectedFile(file);
    setExtractedText("");
    setErrorMessage(null);
    setSuccessMessage(null);
  };

  const handleExtractPdf = async () => {
    if (!selectedFile) {
      setErrorMessage("Please select a PDF file first.");
      return;
    }

    setIsExtracting(true);
    setErrorMessage(null);
    setSuccessMessage(null);

    try {
      const result = await uploadPdfFile(selectedFile);
      setExtractedText(result.extracted_text);
      setShowExtractedPreview(false);
      setSuccessMessage(
        `Extracted ${result.character_count.toLocaleString()} characters from "${result.filename}". PDF indexing: ${result.ingestion_status}.`
      );
      void waitForIngestionJob(result.ingestion_job_id, (job) => {
        setSuccessMessage(`PDF indexing ${job.status}${job.status === "processing" ? ` (${job.processed_chunks}/${job.total_chunks} chunks)` : ""}.`);
      }).catch(() => setSuccessMessage("PDF uploaded; indexing status is currently unavailable."));
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : "Failed to extract PDF text."
      );
    } finally {
      setIsExtracting(false);
    }
  };

  const handleGenerate = async () => {
    if (isGenerating || generationControllerRef.current) return;
    if (!activeLectureText) {
      setErrorMessage(
        inputMode === "pdf"
          ? "Please upload and extract a PDF first."
          : "Please paste your syllabus or lecture content first."
      );
      return;
    }

    setIsGenerating(true);
    setStreamingAgent("");
    setStreamingPreview("");
    setErrorMessage(null);
    setSuccessMessage(null);
    const controller = new AbortController();
    generationControllerRef.current = controller;

    try {
      const result = await generateStudyPackApi(activeLectureText, difficulty, {
        signal: controller.signal,
        onStreamEvent: (event: AIStreamEvent) => {
          if (event.type === "agent_start") {
            setStreamingAgent(event.agent ?? "AI agent");
            setStreamingPreview("");
          } else if (event.type === "delta" && event.content) {
            setStreamingPreview((previous) => previous + event.content);
          }
        },
      });
      const title =
        inputMode === "pdf" && selectedFile
          ? selectedFile.name.replace(/\.pdf$/i, "")
          : activeLectureText.slice(0, 48).replace(/\s+/g, " ").trim() ||
            "Untitled Study Guide";

      setSuccessMessage(
        `Study pack generated successfully using ${result.provider}!`
      );
      onStudyPackGenerated(
        result.study_pack,
        result.provider,
        difficulty,
        title,
        result.agent_providers
      );
    } catch (error) {
      if (controller.signal.aborted) setSuccessMessage("Generation stopped.");
      else setErrorMessage(formatSafeProviderError(error, "Failed to generate study pack."));
    } finally {
      if (generationControllerRef.current === controller) generationControllerRef.current = null;
      setIsGenerating(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Step 1: Input Source */}
      <div className="saas-card p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-lg font-semibold text-ink">
              1. Provide Your Study Material
            </h2>
            <p className="text-sm text-muted">
              Upload a lecture PDF (up to 15 pages) or paste your syllabus text.
            </p>
          </div>

          <div className="inline-flex rounded-xl bg-secondary p-1">
            <button
              type="button"
              onClick={() => {
                setInputMode("pdf");
                setErrorMessage(null);
              }}
              className={`flex items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition-colors ${
                inputMode === "pdf"
                  ? "bg-card text-ink shadow-xs"
                  : "text-muted hover:text-ink"
              }`}
            >
              <Upload className="h-4 w-4" />
              Upload PDF
            </button>
            <button
              type="button"
              onClick={() => {
                setInputMode("text");
                setErrorMessage(null);
              }}
              className={`flex items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition-colors ${
                inputMode === "text"
                  ? "bg-card text-ink shadow-xs"
                  : "text-muted hover:text-ink"
              }`}
            >
              <FileText className="h-4 w-4" />
              Paste Syllabus
            </button>
          </div>
        </div>

        <div className="mt-5">
          {inputMode === "pdf" ? (
            <div className="space-y-4">
              <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-line-strong bg-main px-6 py-8 text-center transition-colors hover:border-accent hover:bg-secondary/60">
                <Upload className="h-8 w-8 text-accent-ink" />
                <span className="mt-2 text-sm font-medium text-ink">
                  {selectedFile
                    ? selectedFile.name
                    : "Click to choose a lecture PDF"}
                </span>
                <span className="mt-1 text-xs text-muted">
                  PDF format only, maximum 15 pages
                </span>
                <input
                  type="file"
                  accept="application/pdf,.pdf"
                  onChange={handleFileChange}
                  className="hidden"
                />
              </label>

              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={handleExtractPdf}
                  disabled={!selectedFile || isExtracting}
                  className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-accent-hover disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {isExtracting ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Extracting PDF Text...
                    </>
                  ) : (
                    <>
                      <FileText className="h-4 w-4" />
                      Extract PDF Text
                    </>
                  )}
                </button>

                {extractedText && (
                  <button
                    type="button"
                    onClick={() =>
                      setShowExtractedPreview((prev) => !prev)
                    }
                    className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-card px-3.5 py-2.5 text-sm font-medium text-ink hover:bg-secondary"
                  >
                    {showExtractedPreview ? (
                      <>
                        Hide Extracted Text
                        <ChevronUp className="h-4 w-4" />
                      </>
                    ) : (
                      <>
                        View Extracted PDF Text
                        <ChevronDown className="h-4 w-4" />
                      </>
                    )}
                  </button>
                )}
              </div>

              {extractedText && showExtractedPreview && (
                <textarea
                  readOnly
                  value={extractedText}
                  rows={10}
                  className="w-full rounded-xl border border-line bg-main p-3.5 text-sm text-ink focus:outline-none"
                />
              )}
            </div>
          ) : (
            <textarea
              value={syllabusText}
              onChange={(e) => setSyllabusText(e.target.value)}
              rows={8}
              placeholder="Paste your syllabus, lecture notes, or study material here..."
              className="w-full rounded-xl border border-line bg-main p-4 text-sm text-ink placeholder:text-muted focus:border-accent focus:bg-card focus:ring-2 focus:ring-accent/15 focus:outline-none"
            />
          )}
        </div>
      </div>

      {/* Step 2: Difficulty Level */}
      <div className="saas-card p-6">
        <h2 className="text-lg font-semibold text-ink">
          2. Select Difficulty Level
        </h2>
        <p className="text-sm text-muted">
          Tailors vocabulary, depth, and question complexity.
        </p>

        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          {DIFFICULTIES.map((item) => {
            const selected = difficulty === item.level;
            return (
              <button
                key={item.level}
                type="button"
                onClick={() => setDifficulty(item.level)}
                className={`rounded-xl border p-4 text-left transition-all ${
                  selected
                    ? "border-accent bg-success-soft/70 ring-2 ring-accent/20"
                    : "border-line bg-main hover:border-line-strong hover:bg-secondary"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold text-ink">
                    {item.level}
                  </span>
                  <span
                    className={`h-2.5 w-2.5 rounded-full ${
                      selected ? "bg-accent" : "bg-line-strong"
                    }`}
                  />
                </div>
                <p className="mt-1.5 text-xs text-muted">
                  {item.description}
                </p>
              </button>
            );
          })}
        </div>
      </div>

      {/* Alerts */}
      {errorMessage && (
        <div className="flex items-start gap-3 rounded-xl border border-line bg-error-soft p-4 text-sm text-error-ink">
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0" />
          <p className="whitespace-pre-line">{errorMessage}</p>
        </div>
      )}

      {successMessage && (
        <div className="flex items-start gap-3 rounded-xl border border-line bg-success-soft p-4 text-sm text-success-ink">
          <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0" />
          <p>{successMessage}</p>
        </div>
      )}

      {isGenerating && (
        <div className="saas-card p-4">
          <div className="mb-2 flex items-center gap-2 text-xs font-semibold text-accent-ink">
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
            {streamingAgent ? `${streamingAgent} is responding` : "Starting AI agents..."}
            <span className="inline-block h-3.5 w-0.5 animate-pulse bg-accent" />
          </div>
          <pre ref={streamPreviewRef} className="max-h-48 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-main p-3 font-mono text-[11px] text-ink">{streamingPreview}</pre>
        </div>
      )}

      {/* Step 3: Generate */}
      <div className="saas-card p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-lg font-semibold text-ink">
              3. Generate Your Study Guide
            </h2>
            <p className="text-sm text-muted">
              Creates summary notes, 20 MCQs, 5 short-answer questions,
              glossary, and study order.
            </p>
          </div>

          <button
            type="button"
            onClick={() => isGenerating ? generationControllerRef.current?.abort() : handleGenerate()}
            disabled={!isGenerating && !activeLectureText}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-accent px-6 py-3 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-accent-hover disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isGenerating ? (
              <>
                <Square className="h-3.5 w-3.5 fill-current" />
                Stop Generation
              </>
            ) : (
              <>
                <Sparkles className="h-4 w-4" />
                Generate Study Guide
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
