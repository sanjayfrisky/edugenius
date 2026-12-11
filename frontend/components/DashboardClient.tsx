"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { BookOpen, ClipboardCheck, Layers, Sparkles } from "lucide-react";
import ChatSidebar from "@/components/ChatSidebar";
import ChatView from "@/components/ChatView";
import InputSection from "@/components/InputSection";
import QuizView from "@/components/QuizView";
import SettingsView from "@/components/SettingsView";
import StudyMaterialsView from "@/components/StudyMaterialsView";
import TopNav, { TopNavSection } from "@/components/TopNav";
import {
  checkBackendHealth,
  generateStudyPackApi,
  listStudyDocumentsApi,
  streamChatMessageApi,
  streamRagQuestionApi,
  uploadPdfFile,
} from "@/lib/api";
import {
  generateUuid,
  loadUserConversations,
  persistConversationUpdate,
  persistDeleteConversation,
  persistMessages,
  persistNewConversation,
  writeLocalConversations,
} from "@/lib/chatStorage";
import { createClient } from "@/lib/supabase/client";
import {
  AgentProviders,
  RAGSource,
  ChatMessage,
  Conversation,
  DifficultyLevel,
  HealthResponse,
  SavedStudySession,
  StudyPack,
  StudyDocumentOption,
} from "@/types/study-pack";

interface AuthenticatedUser {
  id: string;
  email: string;
  fullName: string;
}

interface DashboardClientProps {
  user: AuthenticatedUser;
}

type DashboardSubTab = "generate" | "materials" | "quiz";

function deriveConversationTitle(text: string): string {
  const cleaned = text.replace(/\s+/g, " ").trim();
  if (!cleaned) return "New Chat";
  return cleaned.length > 44 ? `${cleaned.slice(0, 44)}...` : cleaned;
}

export default function DashboardClient({ user }: DashboardClientProps) {
  const router = useRouter();
  const studyStorageKey = `edugenius_sessions_v1_${user.id}`;

  // Navigation & layout state
  const [activeSection, setActiveSection] = useState<TopNavSection>("chat");
  const [dashboardTab, setDashboardTab] =
    useState<DashboardSubTab>("generate");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);

  // Study packs state (existing EduGenius features)
  const [sessions, setSessions] = useState<SavedStudySession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);

  // Chat conversations state
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<
    string | null
  >(null);
  const [difficulty, setDifficulty] = useState<DifficultyLevel>("Beginner");
  const [isSending, setIsSending] = useState(false);
  const streamControllerRef = useRef<AbortController | null>(null);
  const [isUploadingPdf, setIsUploadingPdf] = useState(false);
  const [isGeneratingPack, setIsGeneratingPack] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const [studyDocuments, setStudyDocuments] = useState<StudyDocumentOption[]>([]);
  const [studyDocumentsUserId, setStudyDocumentsUserId] = useState<string | null>(null);
  const [loadedStudyDocumentsUserId, setLoadedStudyDocumentsUserId] = useState<string | null>(null);
  const [selectedDocumentId, setSelectedDocumentId] = useState("");

  // Backend health state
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

  // Load saved study packs from localStorage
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
      } catch {
        // Ignore malformed local storage
      }
    });
    return () => {
      active = false;
    };
  }, [studyStorageKey]);

  useEffect(() => {
    try {
      localStorage.setItem(studyStorageKey, JSON.stringify(sessions));
    } catch {
      // Ignore storage quota errors
    }
  }, [sessions, studyStorageKey]);

  // Load conversations from Supabase (with localStorage fallback)
  useEffect(() => {
    let active = true;
    loadUserConversations(user.id).then(({ conversations: loaded }) => {
      if (!active) return;
      if (loaded.length > 0) {
        setConversations(loaded);
        setActiveConversationId(loaded[0].id);
      }
    });
    return () => {
      active = false;
    };
  }, [user.id]);

  useEffect(() => {
    let active = true;
    listStudyDocumentsApi()
      .then((documents) => {
        if (!active) return;
        setStudyDocuments(documents);
        setStudyDocumentsUserId(user.id);
      })
      .catch((err) => {
        if (!active) return;
        setStudyDocuments([]);
        setStudyDocumentsUserId(user.id);
        setChatError(
          err instanceof Error ? err.message : "Could not load study documents."
        );
      })
      .finally(() => {
        if (active) setLoadedStudyDocumentsUserId(user.id);
      });
    return () => {
      active = false;
    };
  }, [user.id]);

  const visibleStudyDocuments = studyDocumentsUserId === user.id ? studyDocuments : [];
  const isLoadingStudyDocuments = loadedStudyDocumentsUserId !== user.id;
  const activeSelectedDocumentId = visibleStudyDocuments.some(
    (document) => document.id === selectedDocumentId
  ) ? selectedDocumentId : "";

  // Keep localStorage synced for instant refresh persistence
  useEffect(() => {
    writeLocalConversations(user.id, conversations);
  }, [conversations, user.id]);

  const handleLogout = async () => {
    setIsLoggingOut(true);
    try {
      const supabase = createClient();
      await supabase.auth.signOut();
      router.push("/login");
      router.refresh();
    } finally {
      setIsLoggingOut(false);
    }
  };

  const activeSession =
    sessions.find((s) => s.id === activeSessionId) ?? sessions[0] ?? null;

  const activeConversation =
    conversations.find((c) => c.id === activeConversationId) ?? null;

  const ensureActiveConversation = async (
    initialTitle: string
  ): Promise<Conversation> => {
    if (activeConversation) return activeConversation;
    const now = new Date().toISOString();
    const created: Conversation = {
      id: generateUuid(),
      userId: user.id,
      title: initialTitle,
      createdAt: now,
      updatedAt: now,
      messages: [],
    };
    setConversations((prev) => [created, ...prev]);
    setActiveConversationId(created.id);
    await persistNewConversation(created);
    return created;
  };

  const handleNewChat = () => {
    setChatError(null);
    setActiveConversationId(null);
    setActiveSection("chat");
  };

  const handleSelectConversation = (conversationId: string) => {
    setChatError(null);
    setActiveConversationId(conversationId);
    setActiveSection("chat");
  };

  const handleRenameConversation = async (
    conversationId: string,
    newTitle: string
  ) => {
    const updatedAt = new Date().toISOString();
    setConversations((prev) =>
      prev.map((c) =>
        c.id === conversationId ? { ...c, title: newTitle, updatedAt } : c
      )
    );
    await persistConversationUpdate(conversationId, user.id, {
      title: newTitle,
      updatedAt,
    });
  };

  const handleDeleteConversation = async (conversationId: string) => {
    setConversations((prev) => {
      const remaining = prev.filter((c) => c.id !== conversationId);
      if (activeConversationId === conversationId) {
        setActiveConversationId(remaining[0]?.id ?? null);
      }
      return remaining;
    });
    await persistDeleteConversation(conversationId, user.id);
  };

  const handleSendMessage = async (text: string) => {
    setChatError(null);
    setIsSending(true);
    const controller = new AbortController();
    streamControllerRef.current = controller;

    let targetConv: Conversation | null = null;
    let userMsg: ChatMessage | null = null;
    let aiMsg: ChatMessage | null = null;
    let streamedText = "";
    let provider = "";
    let sources: RAGSource[] = [];
    try {
      targetConv = await ensureActiveConversation(
        deriveConversationTitle(text)
      );
      const isFirstMessage = targetConv.messages.length === 0;
      const nextTitle =
        isFirstMessage && targetConv.title === "New Chat"
          ? deriveConversationTitle(text)
          : targetConv.title;

      userMsg = {
        id: generateUuid(),
        conversationId: targetConv.id,
        role: "user",
        content: text,
        createdAt: new Date().toISOString(),
      };
      aiMsg = {
        id: generateUuid(),
        conversationId: targetConv.id,
        role: "assistant",
        content: "",
        createdAt: new Date().toISOString(),
      };

      setConversations((prev) =>
        prev.map((c) =>
          c.id === targetConv!.id
            ? {
                ...c,
                title: nextTitle,
                updatedAt: userMsg!.createdAt,
                messages: [...c.messages, userMsg!, aiMsg!],
              }
            : c
        )
      );

      const contextToSend =
        targetConv.contextText ||
        (activeSession
          ? activeSession.studyPack.summary.join("\n")
          : "");

      const onEvent = (event: { type: string; content?: string; provider?: string; sources?: RAGSource[] }) => {
        if (event.type === "delta" && event.content) {
          streamedText += event.content;
          setConversations((prev) => prev.map((c) =>
            c.id === targetConv!.id
              ? { ...c, messages: c.messages.map((m) =>
                  m.id === aiMsg!.id ? { ...m, content: streamedText } : m
                ) }
              : c
          ));
        } else if (event.type === "provider" && event.provider) {
          provider = event.provider;
        } else if (event.type === "sources" && event.sources) {
          sources = event.sources;
        }
      };
      if (activeSelectedDocumentId) {
        await streamRagQuestionApi(
          text,
          activeSelectedDocumentId,
          difficulty,
          controller.signal,
          onEvent,
        );
      } else {
        await streamChatMessageApi(
          text,
          contextToSend,
          difficulty,
          controller.signal,
          onEvent,
        );
      }

      if (controller.signal.aborted && !streamedText.trim()) {
        setConversations((prev) => prev.map((c) => c.id === targetConv!.id
          ? { ...c, messages: c.messages.filter((m) => m.id !== aiMsg!.id) }
          : c
        ));
        await persistMessages(user.id, [userMsg]);
        return;
      }

      if (!streamedText.trim() && !controller.signal.aborted) {
        throw new Error("The AI returned an empty response. Please try again.");
      }
      let finalContent = streamedText;
      if (sources.length > 0) {
        const sourceLines = sources.map((source) =>
          `[${source.source_id}] ${source.document_name}${source.page_number ? ` — page ${source.page_number}` : ""}`
        );
        finalContent += `\n\nSources:\n${sourceLines.join("\n")}`;
      }
      const completedAt = new Date().toISOString();

      setConversations((prev) =>
        prev.map((c) =>
          c.id === targetConv!.id
            ? {
                ...c,
                title: nextTitle,
                updatedAt: completedAt,
                messages: c.messages.map((m) => m.id === aiMsg!.id
                  ? { ...m, content: finalContent, provider: provider || undefined, createdAt: completedAt }
                  : m),
              }
            : c
        )
      );

      await persistConversationUpdate(targetConv.id, user.id, {
        title: nextTitle,
        updatedAt: completedAt,
      });
      await persistMessages(user.id, [userMsg, { ...aiMsg, content: finalContent, provider: provider || undefined, createdAt: completedAt }]);
    } catch (err) {
      if (targetConv && userMsg && aiMsg) {
        if (streamedText.trim()) {
          const partial = { ...aiMsg, content: streamedText, provider: provider || undefined };
          await persistMessages(user.id, [userMsg, partial]);
        } else {
          setConversations((prev) => prev.map((c) => c.id === targetConv!.id
            ? { ...c, messages: c.messages.filter((m) => m.id !== aiMsg!.id) }
            : c
          ));
          await persistMessages(user.id, [userMsg]);
        }
      }
      if (!controller.signal.aborted) {
        setChatError(err instanceof Error ? err.message : "Failed to get a response from EduGenius AI.");
      }
    } finally {
      if (streamControllerRef.current === controller) streamControllerRef.current = null;
      setIsSending(false);
    }
  };

  const handleStopGeneration = () => {
    streamControllerRef.current?.abort();
  };

  const handleAttachPdf = async (file: File) => {
    setChatError(null);
    setIsUploadingPdf(true);
    try {
      const data = await uploadPdfFile(file);
      const cleanTitle = data.filename.replace(/\.pdf$/i, "");
      const targetConv = await ensureActiveConversation(cleanTitle);
      const now = new Date().toISOString();

      const systemNotice: ChatMessage = {
        id: generateUuid(),
        conversationId: targetConv.id,
        role: "assistant",
        content: `Extracted ${data.character_count.toLocaleString()} characters from "${data.filename}". You can now ask questions about this PDF or click "Generate Full Study Guide" above.`,
        attachmentName: data.filename,
        createdAt: now,
      };

      setConversations((prev) =>
        prev.map((c) =>
          c.id === targetConv.id
            ? {
                ...c,
                title:
                  c.messages.length === 0 ? cleanTitle : c.title,
                contextText: data.extracted_text,
                attachmentName: data.filename,
                updatedAt: now,
                messages: [...c.messages, systemNotice],
              }
            : c
        )
      );

      await persistConversationUpdate(targetConv.id, user.id, {
        title: targetConv.messages.length === 0 ? cleanTitle : targetConv.title,
        contextText: data.extracted_text,
        attachmentName: data.filename,
        updatedAt: now,
      });
      await persistMessages(user.id, [systemNotice]);
    } catch (err) {
      setChatError(
        err instanceof Error ? err.message : "Failed to extract PDF text."
      );
    } finally {
      setIsUploadingPdf(false);
    }
  };

  const handleClearAttachment = async () => {
    if (!activeConversation) return;
    const now = new Date().toISOString();
    setConversations((prev) =>
      prev.map((c) =>
        c.id === activeConversation.id
          ? {
              ...c,
              contextText: undefined,
              attachmentName: undefined,
              updatedAt: now,
            }
          : c
      )
    );
    await persistConversationUpdate(activeConversation.id, user.id, {
      contextText: "",
      attachmentName: "",
      updatedAt: now,
    });
  };

  const handleStudyPackGenerated = (
    studyPack: StudyPack,
    provider: string,
    packDifficulty: DifficultyLevel,
    title: string,
    agentProviders?: AgentProviders
  ) => {
    const newSession: SavedStudySession = {
      id: `${Date.now()}`,
      title,
      difficulty: packDifficulty,
      provider,
      agentProviders,
      createdAt: new Date().toISOString(),
      studyPack,
    };

    setSessions((prev) => [newSession, ...prev]);
    setActiveSessionId(newSession.id);
    setActiveSection("dashboard");
    setDashboardTab("materials");
  };

  const handleGenerateStudyPackFromContext = async () => {
    if (!activeConversation?.contextText) return;
    setChatError(null);
    setIsGeneratingPack(true);
    try {
      const response = await generateStudyPackApi(
        activeConversation.contextText,
        difficulty
      );
      const title =
        activeConversation.attachmentName?.replace(/\.pdf$/i, "") ||
        activeConversation.title ||
        "Study Guide";
      handleStudyPackGenerated(
        response.study_pack,
        response.provider,
        difficulty,
        title,
        response.agent_providers
      );
    } catch (err) {
      setChatError(
        err instanceof Error
          ? err.message
          : "Study pack generation failed."
      );
    } finally {
      setIsGeneratingPack(false);
    }
  };

  const openDashboardTab = (tab: DashboardSubTab) => {
    setDashboardTab(tab);
    setActiveSection("dashboard");
  };

  return (
    <div className="min-h-screen bg-slate-50">
      <TopNav
        activeSection={activeSection}
        onSelectSection={setActiveSection}
        sidebarOpen={sidebarOpen}
        onToggleSidebar={() => setSidebarOpen((prev) => !prev)}
        onToggleMobileDrawer={() => setMobileDrawerOpen((prev) => !prev)}
        backendOnline={backendOnline}
        user={{ fullName: user.fullName, email: user.email }}
        onLogout={handleLogout}
        isLoggingOut={isLoggingOut}
      />

      <div className="flex pt-16">
        <ChatSidebar
          conversations={conversations}
          activeConversationId={activeConversationId}
          onNewChat={handleNewChat}
          onSelectConversation={handleSelectConversation}
          onRenameConversation={handleRenameConversation}
          onDeleteConversation={handleDeleteConversation}
          sidebarOpen={sidebarOpen}
          mobileOpen={mobileDrawerOpen}
          onCloseMobile={() => setMobileDrawerOpen(false)}
          user={{ fullName: user.fullName, email: user.email }}
          onOpenSettings={() => setActiveSection("settings")}
          onLogout={handleLogout}
          isLoggingOut={isLoggingOut}
        />

        <main className="min-w-0 flex-1">
          {activeSection === "chat" && (
            <ChatView
              conversation={activeConversation}
              difficulty={difficulty}
              onChangeDifficulty={setDifficulty}
              onSendMessage={handleSendMessage}
              onStopGeneration={handleStopGeneration}
              onAttachPdf={handleAttachPdf}
              onClearAttachment={handleClearAttachment}
              onGenerateStudyPackFromContext={
                handleGenerateStudyPackFromContext
              }
              onOpenDashboardTab={openDashboardTab}
              studyDocuments={visibleStudyDocuments}
              selectedDocumentId={activeSelectedDocumentId}
              onSelectStudyDocument={setSelectedDocumentId}
              isLoadingStudyDocuments={isLoadingStudyDocuments}
              hasStudyPack={Boolean(activeSession)}
              isSending={isSending}
              isUploadingPdf={isUploadingPdf}
              isGeneratingPack={isGeneratingPack}
              errorMessage={chatError}
            />
          )}

          {activeSection === "dashboard" && (
            <div className="mx-auto max-w-5xl space-y-6 px-4 py-6 sm:px-8">
              <header className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <div className="inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
                      <Sparkles className="h-3.5 w-3.5" />
                      Study Guide Studio
                    </div>
                    <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
                      Welcome back, {user.fullName}
                    </h1>
                  </div>

                  {/* Dashboard Sub-navigation */}
                  <div className="flex flex-wrap gap-1.5 rounded-xl bg-slate-100 p-1">
                    {(
                      [
                        {
                          id: "generate",
                          label: "Generate Study Guide",
                          icon: Sparkles,
                        },
                        {
                          id: "materials",
                          label: "My Study Materials",
                          icon: BookOpen,
                        },
                        {
                          id: "quiz",
                          label: "Quiz (20 MCQs)",
                          icon: ClipboardCheck,
                        },
                      ] as const
                    ).map((tab) => {
                      const Icon = tab.icon;
                      const isActive = dashboardTab === tab.id;
                      return (
                        <button
                          key={tab.id}
                          type="button"
                          onClick={() => setDashboardTab(tab.id)}
                          className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                            isActive
                              ? "bg-white text-indigo-700 shadow-xs"
                              : "text-slate-600 hover:text-slate-900"
                          }`}
                        >
                          <Icon className="h-3.5 w-3.5" />
                          {tab.label}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="mt-5 grid gap-3 sm:grid-cols-3">
                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5">
                    <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
                      <Layers className="h-4 w-4 text-indigo-600" />
                      Saved Study Guides
                    </div>
                    <p className="mt-1 text-xl font-bold text-slate-900">
                      {sessions.length}
                    </p>
                  </div>

                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5">
                    <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
                      <BookOpen className="h-4 w-4 text-indigo-600" />
                      Active Study Pack
                    </div>
                    <p className="mt-1 truncate text-sm font-semibold text-slate-900">
                      {activeSession ? activeSession.title : "None generated"}
                    </p>
                  </div>

                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5">
                    <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
                      <ClipboardCheck className="h-4 w-4 text-indigo-600" />
                      AI Providers Ready
                    </div>
                    <p className="mt-1 text-sm font-semibold text-slate-900">
                      {health?.configured_providers.length
                        ? health.configured_providers.join(" → ")
                        : backendOnline === false
                        ? "Backend Offline"
                        : "Checking..."}
                    </p>
                  </div>
                </div>
              </header>

              {dashboardTab === "generate" && (
                <InputSection onStudyPackGenerated={handleStudyPackGenerated} />
              )}

              {dashboardTab === "materials" && (
                <StudyMaterialsView
                  sessions={sessions}
                  activeSession={activeSession}
                  onSelectSession={setActiveSessionId}
                  onStartQuiz={() => setDashboardTab("quiz")}
                  onGoToGenerate={() => setDashboardTab("generate")}
                />
              )}

              {dashboardTab === "quiz" && (
                <QuizView
                  key={activeSession?.id ?? "empty"}
                  mcqs={activeSession?.studyPack.mcqs ?? []}
                  title={activeSession?.title}
                  onGoToGenerate={() => setDashboardTab("generate")}
                />
              )}
            </div>
          )}

          {activeSection === "settings" && (
            <div className="mx-auto max-w-4xl space-y-6 px-4 py-6 sm:px-8">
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
        </main>
      </div>
    </div>
  );
}
