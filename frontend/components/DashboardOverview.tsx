"use client";

import {
  ArrowRight,
  Award,
  BarChart3,
  BookOpen,
  ClipboardCheck,
  FileText,
  Flame,
  MessageSquare,
  Sparkles,
  TrendingDown,
  TrendingUp,
  Upload,
} from "lucide-react";
import DashboardCard from "@/components/DashboardCard";
import { EmptyState } from "@/components/LoadingIndicator";
import {
  Conversation,
  QuizAttemptRecord,
  SavedStudySession,
  StudyDocumentOption,
} from "@/types/study-pack";

interface DashboardOverviewProps {
  userName: string;
  sessions: SavedStudySession[];
  studyDocuments: StudyDocumentOption[];
  conversations: Conversation[];
  questionsPracticed: number;
  quizHistory?: QuizAttemptRecord[];
  onSelectTab: (tab: "generate" | "materials" | "quiz") => void;
  onSelectSession: (sessionId: string) => void;
  onOpenConversation: (conversationId: string) => void;
  onUploadLecturePdf: () => void;
}

function computeStudyStreakDays(
  sessions: SavedStudySession[],
  conversations: Conversation[],
  quizHistory: QuizAttemptRecord[]
): number {
  const activeDates = new Set<string>();
  const addDate = (iso?: string) => {
    if (!iso) return;
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return;
    activeDates.add(
      `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(
        d.getDate()
      ).padStart(2, "0")}`
    );
  };

  sessions.forEach((s) => addDate(s.createdAt));
  conversations.forEach((c) => {
    addDate(c.updatedAt || c.createdAt);
    c.messages.forEach((m) => addDate(m.createdAt));
  });
  quizHistory.forEach((q) => addDate(q.submittedAt));

  if (activeDates.size === 0) return 0;

  let streak = 0;
  const cursor = new Date();
  for (let i = 0; i < 365; i += 1) {
    const key = `${cursor.getFullYear()}-${String(cursor.getMonth() + 1).padStart(
      2,
      "0"
    )}-${String(cursor.getDate()).padStart(2, "0")}`;
    if (activeDates.has(key)) {
      streak += 1;
      cursor.setDate(cursor.getDate() - 1);
    } else if (i === 0) {
      // Allow streak to continue if user hasn't studied yet today but studied yesterday
      cursor.setDate(cursor.getDate() - 1);
    } else {
      break;
    }
  }
  return streak;
}

export default function DashboardOverview({
  userName,
  sessions,
  studyDocuments,
  conversations,
  questionsPracticed,
  quizHistory = [],
  onSelectTab,
  onSelectSession,
  onOpenConversation,
  onUploadLecturePdf,
}: DashboardOverviewProps) {
  const recentSessions = sessions.slice(0, 4);
  const recentConversations = conversations.slice(0, 4);
  const recentDocuments = studyDocuments.slice(0, 4);
  const recentQuizzes = quizHistory.slice(0, 6);

  const totalMaterialsCount = studyDocuments.length;
  const quizzesTaken = quizHistory.length;
  const averageScore =
    quizzesTaken > 0
      ? Math.round(
          quizHistory.reduce((sum, item) => sum + item.percentage, 0) /
            quizzesTaken
        )
      : null;
  const studyStreak = computeStudyStreakDays(
    sessions,
    conversations,
    quizHistory
  );

  const strongTopics = Array.from(
    new Set(quizHistory.flatMap((item) => item.strongTopics))
  ).slice(0, 4);
  const weakTopics = Array.from(
    new Set(quizHistory.flatMap((item) => item.weakTopics))
  ).slice(0, 4);

  const quickActions = [
    {
      title: "Generate Study Guide",
      description: "Create summary notes, 20 MCQs, Q&As, and glossary.",
      icon: Sparkles,
      accent: "bg-accent-tint text-highlight",
      onClick: () => onSelectTab("generate"),
    },
    {
      title: "Upload Lecture PDF",
      description: "Upload a PDF in chat for grounded RAG Q&A.",
      icon: Upload,
      accent: "bg-accent-tint text-accent-ink",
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
      accent: "bg-accent-tint text-highlight",
      onClick: () => onSelectTab("quiz"),
    },
  ];

  return (
    <div className="space-y-6">
      {/* Real-Data Statistics */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <DashboardCard
          title="Study Streak"
          value={`${studyStreak} ${studyStreak === 1 ? "day" : "days"}`}
          subtitle={
            studyStreak > 0
              ? "Active days from your real history"
              : "Ask a question or take a quiz to start"
          }
          icon={Flame}
          accent="lavender"
        />
        <DashboardCard
          title="Quizzes Taken"
          value={quizzesTaken}
          subtitle={
            questionsPracticed > 0
              ? `${questionsPracticed} total questions practiced`
              : "No quizzes submitted yet"
          }
          icon={ClipboardCheck}
          accent="green"
        />
        <DashboardCard
          title="Average Quiz Score"
          value={averageScore !== null ? `${averageScore}%` : "—"}
          subtitle={
            quizzesTaken > 0
              ? `Across ${quizzesTaken} submitted ${
                  quizzesTaken === 1 ? "quiz" : "quizzes"
                }`
              : "Submit a quiz to see your average"
          }
          icon={Award}
          accent="lavender"
        />
        <DashboardCard
          title="Documents Indexed"
          value={totalMaterialsCount}
          subtitle={
            totalMaterialsCount === 1
              ? "1 study document in Supabase"
              : `${totalMaterialsCount} study documents in Supabase`
          }
          icon={FileText}
          accent="neutral"
        />
      </div>

      {/* Quiz Performance Chart & Strong/Weak Topics */}
      <div className="grid gap-6 lg:grid-cols-3">
        <section className="saas-card p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="flex items-center gap-2 text-base font-semibold text-ink">
                <BarChart3 className="h-4 w-4 text-highlight" />
                Recent Quiz Performance
              </h2>
              <p className="text-xs text-muted">
                Actual scores from your submitted quizzes
              </p>
            </div>
            {quizzesTaken > 0 && (
              <span className="rounded-full bg-accent-tint px-2.5 py-0.5 text-xs font-semibold text-highlight">
                Latest: {recentQuizzes[0].percentage}%
              </span>
            )}
          </div>

          {recentQuizzes.length === 0 ? (
            <EmptyState
              compact
              icon={BarChart3}
              title="No Quiz Data Yet"
              description="Complete a quiz in Quiz Mode to chart your real performance over time."
            />
          ) : (
            <div className="space-y-3">
              <div className="flex h-40 items-end gap-3 rounded-xl border border-line bg-main p-4">
                {[...recentQuizzes].reverse().map((attempt) => (
                  <div
                    key={attempt.id}
                    className="flex flex-1 flex-col items-center gap-1.5"
                  >
                    <span className="text-[11px] font-semibold text-ink">
                      {Math.round(attempt.percentage)}%
                    </span>
                    <div className="flex h-24 w-full items-end justify-center">
                      <div
                        className="w-full max-w-10 rounded-t-lg bg-highlight transition-all duration-300"
                        style={{
                          height: `${Math.max(8, Math.round(attempt.percentage))}%`,
                        }}
                        title={`${attempt.title}: ${attempt.score}/${attempt.total} (${attempt.percentage}%)`}
                      />
                    </div>
                    <span className="max-w-full truncate text-[10px] text-muted">
                      {new Date(attempt.submittedAt).toLocaleDateString([], {
                        month: "short",
                        day: "numeric",
                      })}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>

        <section className="saas-card p-5">
          <h2 className="text-base font-semibold text-ink">Learning Insights</h2>
          <p className="text-xs text-muted">
            Topics derived from your quiz answers
          </p>

          {strongTopics.length === 0 && weakTopics.length === 0 ? (
            <div className="mt-4">
              <EmptyState
                compact
                icon={Sparkles}
                title="No Topic Insights Yet"
                description="Submit a quiz to identify strong areas and knowledge gaps."
              />
            </div>
          ) : (
            <div className="mt-4 space-y-4">
              <div>
                <p className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-ink">
                  <TrendingUp className="h-3.5 w-3.5 text-highlight" />
                  Strong Topics
                </p>
                {strongTopics.length === 0 ? (
                  <p className="text-xs text-muted">None recorded yet.</p>
                ) : (
                  <ul className="space-y-1.5">
                    {strongTopics.map((topic) => (
                      <li
                        key={topic}
                        className="truncate rounded-lg border border-line bg-main px-2.5 py-1.5 text-xs text-ink"
                      >
                        {topic}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div>
                <p className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-error-ink">
                  <TrendingDown className="h-3.5 w-3.5" />
                  Review Needed
                </p>
                {weakTopics.length === 0 ? (
                  <p className="text-xs text-muted">No missed questions recorded.</p>
                ) : (
                  <ul className="space-y-1.5">
                    {weakTopics.map((topic) => (
                      <li
                        key={topic}
                        className="truncate rounded-lg border border-line bg-error-soft px-2.5 py-1.5 text-xs text-error-ink"
                      >
                        {topic}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}
        </section>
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
                <span className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-highlight">
                  Open <ArrowRight className="h-3 w-3" />
                </span>
              </button>
            );
          })}
        </div>
      </section>

      {/* Recent Documents, Study Guides & Conversations */}
      <div className="grid gap-6 lg:grid-cols-3">
        <section className="saas-card p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-ink">
                Recent Documents
              </h2>
              <p className="text-xs text-muted">Uploaded PDFs in Supabase</p>
            </div>
          </div>

          {recentDocuments.length === 0 ? (
            <EmptyState
              compact
              icon={FileText}
              title="No Documents Yet"
              description="Attach a PDF in Chat to index it for grounded Q&A."
            />
          ) : (
            <ul className="space-y-2.5">
              {recentDocuments.map((doc) => (
                <li key={doc.id}>
                  <button
                    type="button"
                    onClick={onUploadLecturePdf}
                    className="flex w-full items-center justify-between gap-3 rounded-xl border border-line bg-main px-3.5 py-2.5 text-left transition hover:border-highlight hover:bg-secondary"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-ink">
                        {doc.name}
                      </p>
                      <p className="text-xs text-muted">
                        ID: {doc.id.slice(0, 8)}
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
                Recent Study Guides
              </h2>
              <p className="text-xs text-muted">
                Latest study packs, {userName}
              </p>
            </div>
            {sessions.length > 0 && (
              <button
                type="button"
                onClick={() => onSelectTab("materials")}
                className="text-xs font-semibold text-highlight hover:underline"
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
                    className="flex w-full items-center justify-between gap-3 rounded-xl border border-line bg-main px-3.5 py-2.5 text-left transition hover:border-highlight hover:bg-secondary"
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
              <p className="text-xs text-muted">Resume your AI study chats</p>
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
                    className="flex w-full items-center justify-between gap-3 rounded-xl border border-line bg-main px-3.5 py-2.5 text-left transition hover:border-highlight hover:bg-secondary"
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
