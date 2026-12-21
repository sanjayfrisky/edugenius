import { Award, ClipboardCheck, FileText, Flame } from "lucide-react";
import DashboardCard from "@/components/DashboardCard";

interface OverviewStatsProps {
  studyStreak: number;
  quizzesTaken: number;
  questionsPracticed: number;
  averageScore: number | null;
  totalMaterialsCount: number;
}

export default function OverviewStats({
  studyStreak,
  quizzesTaken,
  questionsPracticed,
  averageScore,
  totalMaterialsCount,
}: OverviewStatsProps) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <DashboardCard
        title="Study Streak"
        value={`${studyStreak} ${studyStreak === 1 ? "day" : "days"}`}
        subtitle={studyStreak > 0 ? "Active days from your real history" : "Ask a question or take a quiz to start"}
        icon={Flame}
        accent="lavender"
      />
      <DashboardCard
        title="Quizzes Taken"
        value={quizzesTaken}
        subtitle={questionsPracticed > 0 ? `${questionsPracticed} total questions practiced` : "No quizzes submitted yet"}
        icon={ClipboardCheck}
        accent="green"
      />
      <DashboardCard
        title="Average Quiz Score"
        value={averageScore !== null ? `${averageScore}%` : "—"}
        subtitle={quizzesTaken > 0 ? `Across ${quizzesTaken} submitted ${quizzesTaken === 1 ? "quiz" : "quizzes"}` : "Submit a quiz to see your average"}
        icon={Award}
        accent="lavender"
      />
      <DashboardCard
        title="Documents Indexed"
        value={totalMaterialsCount}
        subtitle={totalMaterialsCount === 1 ? "1 study document in Supabase" : `${totalMaterialsCount} study documents in Supabase`}
        icon={FileText}
        accent="neutral"
      />
    </div>
  );
}
