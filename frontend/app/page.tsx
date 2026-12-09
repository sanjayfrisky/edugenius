"use client";

import { useCallback, useEffect, useState } from "react";
import { BookOpen, ClipboardCheck, Layers, Sparkles } from "lucide-react";
import InputSection from "@/components/InputSection";
import QuizView from "@/components/QuizView";
import SettingsView from "@/components/SettingsView";
import Sidebar, { NavTab } from "@/components/Sidebar";
import StudyMaterialsView from "@/components/StudyMaterialsView";
import { checkBackendHealth } from "@/lib/api";
import {
  DifficultyLevel,
  HealthResponse,
  SavedStudySession,
  StudyPack,
} from "@/types/study-pack";

const STORAGE_KEY = "edugenius_sessions_v1";

export default function HomePage() {
  const [activeTab, setActiveTab] = useState<NavTab>("dashboard");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [sessions, setSessions] = useState<SavedStudySession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [backendOnline, setBackendOnline] = useState<boolean | null>(null);

  const refreshHealth = useCallback(async () => {
    try {
      const data = await checkBackendHealth();
      setHealth(data);
      setBackendOnline(true);
    } catch {
      setHealth(null);
      setBackendOnline(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    checkBackendHealth()
      .then((data) => {
        if (!active) return;
        setHealth(data);
        setBackendOnline(true);
      })
      .catch(() => {
        if (!active) return;
        setHealth(null);
        setBackendOnline(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (!active) return;
      try {
        const raw = localStorage.getItem(STORAGE_KEY);
        if (raw) {
          const parsed: SavedStudySession[] = JSON.parse(raw);
          if (Array.isArray(parsed) && parsed.length > 0) {
            setSessions(parsed);
            setActiveSessionId(parsed[0].id);
          }
        }
      } catch {
        // Ignore malformed local storage
      }
    });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(sessions));
    } catch {
      // Ignore storage quota errors
    }
  }, [sessions]);

  const activeSession =
    sessions.find((s) => s.id === activeSessionId) ?? sessions[0] ?? null;

  const handleStudyPackGenerated = (
    studyPack: StudyPack,
    provider: string,
    difficulty: DifficultyLevel,
    title: string
  ) => {
    const newSession: SavedStudySession = {
      id: `${Date.now()}`,
      title,
      difficulty,
      provider,
      createdAt: new Date().toISOString(),
      studyPack,
    };

    setSessions((prev) => [newSession, ...prev]);
    setActiveSessionId(newSession.id);
    setActiveTab("materials");
  };

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 lg:flex-row">
      <Sidebar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        hasStudyPack={Boolean(activeSession)}
        backendOnline={backendOnline}
        mobileOpen={mobileMenuOpen}
        onToggleMobile={setMobileMenuOpen}
      />

      <main className="flex-1 px-4 py-6 sm:px-8 lg:px-10 lg:py-8">
        <div className="mx-auto max-w-5xl">
          {activeTab === "dashboard" && (
            <div className="space-y-8">
              <header className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
                <div className="inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
                  <Sparkles className="h-3.5 w-3.5" />
                  AI-Powered Study Guide Generator
                </div>
                <h1 className="mt-3 text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
                  Welcome to EduGenius AI
                </h1>
                <p className="mt-2 max-w-2xl text-sm text-slate-600 sm:text-base">
                  Upload your lecture PDF or paste your syllabus to generate
                  structured summary notes, 20 interactive MCQs, 5 short-answer
                  questions, a key terms glossary, and a personalized study
                  order.
                </p>

                <div className="mt-6 grid gap-4 sm:grid-cols-3">
                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                    <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
                      <Layers className="h-4 w-4 text-indigo-600" />
                      Saved Study Guides
                    </div>
                    <p className="mt-1.5 text-2xl font-bold text-slate-900">
                      {sessions.length}
                    </p>
                  </div>

                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                    <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
                      <BookOpen className="h-4 w-4 text-indigo-600" />
                      Active Study Pack
                    </div>
                    <p className="mt-1.5 truncate text-sm font-semibold text-slate-900">
                      {activeSession ? activeSession.title : "None generated"}
                    </p>
                  </div>

                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                    <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
                      <ClipboardCheck className="h-4 w-4 text-indigo-600" />
                      AI Providers Ready
                    </div>
                    <p className="mt-1.5 text-sm font-semibold text-slate-900">
                      {health?.configured_providers.length
                        ? health.configured_providers.join(" → ")
                        : backendOnline === false
                        ? "Backend Offline"
                        : "Checking..."}
                    </p>
                  </div>
                </div>
              </header>

              <InputSection onStudyPackGenerated={handleStudyPackGenerated} />
            </div>
          )}

          {activeTab === "generate" && (
            <div className="space-y-6">
              <div>
                <h1 className="text-2xl font-bold text-slate-900">
                  Generate Study Guide
                </h1>
                <p className="mt-1 text-sm text-slate-500">
                  Provide lecture content and choose your difficulty level.
                </p>
              </div>
              <InputSection onStudyPackGenerated={handleStudyPackGenerated} />
            </div>
          )}

          {activeTab === "materials" && (
            <div className="space-y-6">
              <div>
                <h1 className="text-2xl font-bold text-slate-900">
                  My Study Materials
                </h1>
                <p className="mt-1 text-sm text-slate-500">
                  Review your generated notes, short-answer questions, glossary,
                  and export files.
                </p>
              </div>
              <StudyMaterialsView
                sessions={sessions}
                activeSession={activeSession}
                onSelectSession={setActiveSessionId}
                onStartQuiz={() => setActiveTab("quiz")}
                onGoToGenerate={() => setActiveTab("generate")}
              />
            </div>
          )}

          {activeTab === "quiz" && (
            <div className="space-y-6">
              <div>
                <h1 className="text-2xl font-bold text-slate-900">
                  Interactive MCQ Quiz
                </h1>
                <p className="mt-1 text-sm text-slate-500">
                  Test your understanding with 20 AI-generated multiple-choice
                  questions.
                </p>
              </div>
              <QuizView
                key={activeSession?.id ?? "empty"}
                mcqs={activeSession?.studyPack.mcqs ?? []}
                title={activeSession?.title}
                onGoToGenerate={() => setActiveTab("generate")}
              />
            </div>
          )}

          {activeTab === "settings" && (
            <div className="space-y-6">
              <div>
                <h1 className="text-2xl font-bold text-slate-900">Settings</h1>
                <p className="mt-1 text-sm text-slate-500">
                  Inspect backend connectivity and configured AI provider
                  fallback status.
                </p>
              </div>
              <SettingsView
                health={health}
                backendOnline={backendOnline}
                onRefreshHealth={refreshHealth}
              />
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
