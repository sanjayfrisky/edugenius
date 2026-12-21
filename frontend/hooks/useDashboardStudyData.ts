"use client";

import { useEffect, useState } from "react";
import { generateUuid } from "@/lib/chatStorage";
import { AgentProviders, DifficultyLevel, QuizAttemptRecord, SavedStudySession, StudyPack } from "@/types/study-pack";

interface QuizSummary {
  answeredCount: number;
  score: number;
  total: number;
  percentage: number;
  weakTopics: string[];
  strongTopics: string[];
}

export default function useDashboardStudyData(userId: string) {
  const studyStorageKey = `edugenius_sessions_v1_${userId}`;
  const practicedStorageKey = `edugenius_practiced_v1_${userId}`;
  const quizHistoryStorageKey = `edugenius_quiz_history_v1_${userId}`;
  const [sessions, setSessions] = useState<SavedStudySession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [questionsPracticed, setQuestionsPracticed] = useState(0);
  const [quizHistory, setQuizHistory] = useState<QuizAttemptRecord[]>([]);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (!active) return;
      try {
        const raw = localStorage.getItem(studyStorageKey);
        if (raw) {
          const parsed: SavedStudySession[] = JSON.parse(raw);
          if (Array.isArray(parsed) && parsed.length > 0) {
            setSessions(parsed);
            setActiveSessionId(parsed[0].id);
          }
        }
        const rawPracticed = localStorage.getItem(practicedStorageKey);
        if (rawPracticed) {
          const parsedCount = Number(rawPracticed);
          if (!Number.isNaN(parsedCount) && parsedCount >= 0) setQuestionsPracticed(parsedCount);
        }
        const rawQuizHistory = localStorage.getItem(quizHistoryStorageKey);
        if (rawQuizHistory) {
          const parsedHistory: QuizAttemptRecord[] = JSON.parse(rawQuizHistory);
          if (Array.isArray(parsedHistory)) setQuizHistory(parsedHistory);
        }
      } catch {
        // Ignore malformed local storage.
      }
    });
    return () => { active = false; };
  }, [studyStorageKey, practicedStorageKey, quizHistoryStorageKey]);

  useEffect(() => {
    try {
      localStorage.setItem(studyStorageKey, JSON.stringify(sessions));
    } catch {
      // Ignore storage quota errors.
    }
  }, [sessions, studyStorageKey]);

  const activeSession = sessions.find((session) => session.id === activeSessionId) ?? sessions[0] ?? null;

  const saveStudyPack = (
    studyPack: StudyPack,
    provider: string,
    difficulty: DifficultyLevel,
    title: string,
    agentProviders?: AgentProviders,
  ) => {
    const session: SavedStudySession = {
      id: `${Date.now()}`, title, difficulty, provider, agentProviders,
      createdAt: new Date().toISOString(), studyPack,
    };
    setSessions((current) => [session, ...current]);
    setActiveSessionId(session.id);
  };

  const recordQuiz = (summary: QuizSummary) => {
    setQuestionsPracticed((current) => {
      const next = current + summary.answeredCount;
      try { localStorage.setItem(practicedStorageKey, String(next)); } catch { /* Ignore storage quota errors. */ }
      return next;
    });
    const record: QuizAttemptRecord = {
      id: generateUuid(), title: activeSession?.title || "Study Guide Quiz",
      score: summary.score, total: summary.total, percentage: summary.percentage,
      difficulty: activeSession?.difficulty, weakTopics: summary.weakTopics,
      strongTopics: summary.strongTopics, submittedAt: new Date().toISOString(),
    };
    setQuizHistory((current) => {
      const next = [record, ...current].slice(0, 20);
      try { localStorage.setItem(quizHistoryStorageKey, JSON.stringify(next)); } catch { /* Ignore storage quota errors. */ }
      return next;
    });
  };

  const clearStudyData = () => {
    setSessions([]);
    setActiveSessionId(null);
    setQuestionsPracticed(0);
    setQuizHistory([]);
    try {
      localStorage.removeItem(studyStorageKey);
      localStorage.removeItem(practicedStorageKey);
      localStorage.removeItem(quizHistoryStorageKey);
    } catch {
      // Ignore storage errors.
    }
  };

  return {
    sessions, setSessions, activeSession, activeSessionId, setActiveSessionId,
    questionsPracticed, quizHistory, saveStudyPack, recordQuiz, clearStudyData,
  };
}
