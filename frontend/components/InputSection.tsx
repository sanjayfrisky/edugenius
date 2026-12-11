"use client";

import { useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FileText,
  Loader2,
  Sparkles,
  Upload,
} from "lucide-react";
import { generateStudyPackApi, uploadPdfFile } from "@/lib/api";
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
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const activeLectureText =
    inputMode === "pdf" ? extractedText : syllabusText.trim();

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
        `Extracted ${result.character_count.toLocaleString()} characters from "${result.filename}".`
      );
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : "Failed to extract PDF text."
      );
    } finally {
      setIsExtracting(false);
    }
  };

  const handleGenerate = async () => {
    if (!activeLectureText) {
      setErrorMessage(
        inputMode === "pdf"
          ? "Please upload and extract a PDF first."
          : "Please paste your syllabus or lecture content first."
      );
      return;
    }

    setIsGenerating(true);
    setErrorMessage(null);
    setSuccessMessage(null);

    try {
      const result = await generateStudyPackApi(activeLectureText, difficulty);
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
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "Failed to generate study pack."
      );
    } finally {
      setIsGenerating(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Step 1: Input Source */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">
              1. Provide Your Study Material
            </h2>
            <p className="text-sm text-slate-500">
              Upload a lecture PDF (up to 15 pages) or paste your syllabus text.
            </p>
          </div>

          <div className="inline-flex rounded-xl bg-slate-100 p-1">
            <button
              type="button"
              onClick={() => {
                setInputMode("pdf");
                setErrorMessage(null);
              }}
              className={`flex items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition-colors ${
                inputMode === "pdf"
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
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
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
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
              <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-slate-50/70 px-6 py-8 text-center transition-colors hover:border-indigo-400 hover:bg-indigo-50/30">
                <Upload className="h-8 w-8 text-indigo-600" />
                <span className="mt-2 text-sm font-medium text-slate-800">
                  {selectedFile
                    ? selectedFile.name
                    : "Click to choose a lecture PDF"}
                </span>
                <span className="mt-1 text-xs text-slate-500">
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
                  className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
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
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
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
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-sm text-slate-700 focus:outline-none"
                />
              )}
            </div>
          ) : (
            <textarea
              value={syllabusText}
              onChange={(e) => setSyllabusText(e.target.value)}
              rows={8}
              placeholder="Paste your syllabus, lecture notes, or study material here..."
              className="w-full rounded-xl border border-slate-300 bg-white p-4 text-sm text-slate-800 placeholder:text-slate-400 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 focus:outline-none"
            />
          )}
        </div>
      </div>

      {/* Step 2: Difficulty Level */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold text-slate-900">
          2. Select Difficulty Level
        </h2>
        <p className="text-sm text-slate-500">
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
                    ? "border-indigo-600 bg-indigo-50/70 ring-2 ring-indigo-600/20"
                    : "border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span
                    className={`text-sm font-semibold ${
                      selected ? "text-indigo-900" : "text-slate-900"
                    }`}
                  >
                    {item.level}
                  </span>
                  <span
                    className={`h-2.5 w-2.5 rounded-full ${
                      selected ? "bg-indigo-600" : "bg-slate-300"
                    }`}
                  />
                </div>
                <p className="mt-1.5 text-xs text-slate-600">
                  {item.description}
                </p>
              </button>
            );
          })}
        </div>
      </div>

      {/* Alerts */}
      {errorMessage && (
        <div className="flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
          <p className="whitespace-pre-line">{errorMessage}</p>
        </div>
      )}

      {successMessage && (
        <div className="flex items-start gap-3 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
          <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
          <p>{successMessage}</p>
        </div>
      )}

      {/* Step 3: Generate */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">
              3. Generate Your Study Guide
            </h2>
            <p className="text-sm text-slate-500">
              Creates summary notes, 20 MCQs, 5 short-answer questions,
              glossary, and study order.
            </p>
          </div>

          <button
            type="button"
            onClick={handleGenerate}
            disabled={isGenerating || !activeLectureText}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-6 py-3 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isGenerating ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Generating Study Pack...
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
