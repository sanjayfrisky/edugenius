"use client";

import { BookOpen, ClipboardCheck, LayoutGrid, Sparkles } from "lucide-react";
import DashboardOverview from "@/components/DashboardOverview";
import InputSection from "@/components/InputSection";
import QuizView from "@/components/QuizView";
import StudyMaterialsView from "@/components/StudyMaterialsView";
import { Conversation, DifficultyLevel, QuizAttemptRecord, SavedStudySession, StudyDocumentOption } from "@/types/study-pack";

type DashboardSubTab = "overview" | "generate" | "materials" | "quiz";

interface DashboardWorkspaceProps {
  userName: string;
  tab: DashboardSubTab;
  onChangeTab: (tab: DashboardSubTab) => void;
  sessions: SavedStudySession[];
  activeSession: SavedStudySession | null;
  questionsPracticed: number;
  quizHistory: QuizAttemptRecord[];
  conversations: Conversation[];
  studyDocuments: StudyDocumentOption[];
  onSelectSession: (id: string) => void;
  onOpenConversation: (id: string) => void;
  onUploadPdf: () => void;
  onStudyPackGenerated: (
    pack: SavedStudySession["studyPack"],
    provider: string,
    difficulty: DifficultyLevel,
    title: string,
    agentProviders?: SavedStudySession["agentProviders"],
  ) => void;
  onQuizSubmitted: (summary: {
    answeredCount: number;
    score: number;
    total: number;
    percentage: number;
    weakTopics: string[];
    strongTopics: string[];
  }) => void;
}

const tabs = [
  { id: "overview", label: "Overview", icon: LayoutGrid },
  { id: "generate", label: "Generate Study Guide", icon: Sparkles },
  { id: "materials", label: "My Study Materials", icon: BookOpen },
  { id: "quiz", label: "Quiz (20 MCQs)", icon: ClipboardCheck },
] as const;

export default function DashboardWorkspace({
  userName,
  tab,
  onChangeTab,
  sessions,
  activeSession,
  questionsPracticed,
  quizHistory,
  conversations,
  studyDocuments,
  onSelectSession,
  onOpenConversation,
  onUploadPdf,
  onStudyPackGenerated,
  onQuizSubmitted,
}: DashboardWorkspaceProps) {
  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:px-8">
      <header className="saas-card p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full bg-success-soft px-3 py-1 text-xs font-semibold text-success-ink">
              <Sparkles className="h-3.5 w-3.5" />
              Study Guide Studio
            </div>
            <h1 className="mt-2 text-2xl font-bold tracking-tight text-ink">Welcome back, {userName}</h1>
          </div>
          <div className="flex flex-wrap gap-1.5 rounded-xl bg-secondary p-1">
            {tabs.map((item) => {
              const Icon = item.icon;
              const selected = tab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onChangeTab(item.id)}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${selected ? "bg-card text-accent-ink shadow-xs" : "text-muted hover:text-ink"}`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {item.label}
                </button>
              );
            })}
          </div>
        </div>
      </header>
      {tab === "overview" && (
        <DashboardOverview
          userName={userName}
          sessions={sessions}
          studyDocuments={studyDocuments}
          conversations={conversations}
          questionsPracticed={questionsPracticed}
          quizHistory={quizHistory}
          onSelectTab={onChangeTab}
          onSelectSession={onSelectSession}
          onOpenConversation={onOpenConversation}
          onUploadLecturePdf={onUploadPdf}
        />
      )}
      {tab === "generate" && <InputSection onStudyPackGenerated={onStudyPackGenerated} />}
      {tab === "materials" && (
        <StudyMaterialsView
          sessions={sessions}
          activeSession={activeSession}
          onSelectSession={onSelectSession}
          onStartQuiz={() => onChangeTab("quiz")}
          onGoToGenerate={() => onChangeTab("generate")}
        />
      )}
      {tab === "quiz" && (
        <QuizView
          key={activeSession?.id ?? "empty"}
          mcqs={activeSession?.studyPack.mcqs ?? []}
          title={activeSession?.title}
          onGoToGenerate={() => onChangeTab("generate")}
          onQuizSubmitted={onQuizSubmitted}
        />
      )}
    </div>
  );
}
