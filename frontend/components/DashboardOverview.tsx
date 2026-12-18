"use client";

import {
  ArrowRight,
  BookOpen,
  ClipboardCheck,
  FileText,
  Layers,
  MessageSquare,
  Sparkles,
  Upload,
} from "lucide-react";
import DashboardCard from "@/components/DashboardCard";
import { EmptyState } from "@/components/LoadingIndicator";
import {
  Conversation,
  SavedStudySession,
  StudyDocumentOption,
} from "@/types/study-pack";

interface DashboardOverviewProps {
  userName: string;
  sessions: SavedStudySession[];
  studyDocuments: StudyDocumentOption[];
  conversations: Conversation[];
  questionsPracticed: number;
  onSelectTab: (tab: "generate" | "materials" | "quiz") => void;
  onSelectSession: (sessionId: string) => void;
  onOpenConversation: (conversationId: string) => void;
  onUploadLecturePdf: () => void;
}

export default function DashboardOverview({
  userName,
  sessions,
  studyDocuments,
  conversations,
  questionsPracticed,
  onSelectTab,
  onSelectSession,
  onOpenConversation,
  onUploadLecturePdf,
}: DashboardOverviewProps) {
  const recentSessions = sessions.slice(0, 4);
  const recentConversations = conversations.slice(0, 4);
  const totalMaterialsCount = studyDocuments.length;

  const quickActions = [
    {
      title: "Generate Study Guide",
      description: "Create summary notes, 20 MCQs, Q&As, and glossary.",
      icon: Sparkles,
      accent: "bg-success-soft text-success-ink",
      onClick: () => onSelectTab("generate"),
    },
    {
      title: "Upload Lecture PDF",
      description: "Upload a PDF in chat for grounded RAG Q&A.",
      icon: Upload,
      accent: "bg-lavender-soft text-lavender-ink",
      onClick: onUploadLecturePdf,
    },
    {
      title: "My Study Materials",
      description: "Review saved summaries, terms, and export files.",
      icon: BookOpen,
      accent: "bg-secondary text-accent-ink",
      onClick: () => onSelectTab("materials"),
    },
    {
      title: "Interactive MCQ Quiz",
      description: "Test your knowledge with instant explanations.",
      icon: ClipboardCheck,
      accent: "bg-success-soft text-success-ink",
      onClick: () => onSelectTab("quiz"),
    },
  ];

  return (
    <div className="space-y-6">
      {/* Real-Data Statistics */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <DashboardCard
          title="Total Study Materials"
          value={totalMaterialsCount}
          subtitle={
            totalMaterialsCount === 1
              ? "1 uploaded document in Supabase"
              : `${totalMaterialsCount} uploaded documents in Supabase`
          }
          icon={FileText}
          accent="neutral"
        />
        <DashboardCard
          title="Generated Study Guides"
          value={sessions.length}
          subtitle={
            sessions.length > 0
              ? `Latest: ${sessions[0].title}`
              : "No study guides generated yet"
          }
          icon={Layers}
          accent="green"
        />
        <DashboardCard
          title="Questions Practiced"
          value={questionsPracticed}
          subtitle={
            questionsPracticed > 0
              ? "Completed across submitted quizzes"
              : "Submit a quiz to record practice"
          }
          icon={ClipboardCheck}
          accent="lavender"
        />
      </div>

      {/* Quick Actions */}
      <section>
        <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-muted">
          Quick Actions
        </h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {quickActions.map((action) => {
            const Icon = action.icon;
            return (
              <button
                key={action.title}
                type="button"
                onClick={action.onClick}
                className="saas-card saas-card-interactive flex flex-col justify-between p-4 text-left"
              >
                <div>
                  <div
                    className={`flex h-9 w-9 items-center justify-center rounded-xl ${action.accent}`}
                  >
                    <Icon className="h-4 w-4" />
                  </div>
                  <p className="mt-3 text-sm font-semibold text-ink">
                    {action.title}
                  </p>
                  <p className="mt-1 text-xs text-muted">
                    {action.description}
                  </p>
                </div>
                <span className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-accent-ink">
                  Open <ArrowRight className="h-3 w-3" />
                </span>
              </button>
            );
          })}
        </div>
      </section>

      {/* Recent Study Materials & Recent Conversations */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="saas-card p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-ink">
                Recent Study Guides
              </h2>
              <p className="text-xs text-muted">
                Your latest generated study packs, {userName}
              </p>
            </div>
            {sessions.length > 0 && (
              <button
                type="button"
                onClick={() => onSelectTab("materials")}
                className="text-xs font-semibold text-accent-ink hover:underline"
              >
                View all
              </button>
            )}
          </div>

          {recentSessions.length === 0 ? (
            <EmptyState
              compact
              icon={BookOpen}
              title="No Study Guides Yet"
              description="Generate a study guide from a lecture PDF or syllabus to see it here."
            />
          ) : (
            <ul className="space-y-2.5">
              {recentSessions.map((session) => (
                <li key={session.id}>
                  <button
                    type="button"
                    onClick={() => {
                      onSelectSession(session.id);
                      onSelectTab("materials");
                    }}
                    className="flex w-full items-center justify-between gap-3 rounded-xl border border-line bg-main px-3.5 py-2.5 text-left transition hover:border-line-strong hover:bg-secondary"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-ink">
                        {session.title}
                      </p>
                      <p className="text-xs text-muted">
                        {session.difficulty} • {session.studyPack.mcqs.length} MCQs
                      </p>
                    </div>
                    <ArrowRight className="h-4 w-4 shrink-0 text-muted" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="saas-card p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-ink">
                Recent Conversations
              </h2>
              <p className="text-xs text-muted">
                Resume your AI study chats
              </p>
            </div>
          </div>

          {recentConversations.length === 0 ? (
            <EmptyState
              compact
              icon={MessageSquare}
              title="No Conversations Yet"
              description="Start a chat or upload a lecture PDF to ask questions."
            />
          ) : (
            <ul className="space-y-2.5">
              {recentConversations.map((conv) => (
                <li key={conv.id}>
                  <button
                    type="button"
                    onClick={() => onOpenConversation(conv.id)}
                    className="flex w-full items-center justify-between gap-3 rounded-xl border border-line bg-main px-3.5 py-2.5 text-left transition hover:border-line-strong hover:bg-secondary"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-ink">
                        {conv.title}
                      </p>
                      <p className="text-xs text-muted">
                        {conv.messages.length} message
                        {conv.messages.length === 1 ? "" : "s"}
                        {conv.attachmentName ? ` • ${conv.attachmentName}` : ""}
                      </p>
                    </div>
                    <ArrowRight className="h-4 w-4 shrink-0 text-muted" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
