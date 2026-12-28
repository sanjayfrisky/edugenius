"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import ChatView from "@/components/ChatView";
import PluginsView from "@/components/PluginsView";
import DashboardWorkspace from "@/components/DashboardWorkspace";
import ResponsiveLayout from "@/components/ResponsiveLayout";
import SettingsView from "@/components/SettingsView";
import useDashboardStudyData from "@/hooks/useDashboardStudyData";
import { TopNavSection } from "@/components/TopNav";
import {
  checkBackendHealth,
  formatSafeProviderError,
  generateStudyPackApi,
  getLatestIngestionJobForDocumentApi,
  retryIngestionJobApi,
  waitForIngestionJob,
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
import { deduplicateSources, formatSourcesSection } from "@/lib/citations";
import { createClient } from "@/lib/supabase/client";
import {
  AgentProviders,
  RAGSource,
  ChatMessage,
  Conversation,
  DifficultyLevel,
  HealthResponse,
  IngestionJobStatus,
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

type DashboardSubTab = "overview" | "generate" | "materials" | "quiz";

function deriveConversationTitle(text: string): string {
  const cleaned = text.replace(/\s+/g, " ").trim();
  if (!cleaned) return "New Chat";
  return cleaned.length > 44 ? `${cleaned.slice(0, 44)}...` : cleaned;
}

export default function DashboardClient({ user }: DashboardClientProps) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const activeConversationStorageKey = `edugenius_active_conversation_v1_${user.id}`;

  // Navigation & layout state
  const [activeSection, setActiveSection] = useState<TopNavSection>(() =>
    searchParams.get("drive") ? "settings" : "chat"
  );
  const [dashboardTab, setDashboardTab] =
    useState<DashboardSubTab>("overview");
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);

  const driveCallbackResult = searchParams.get("drive");

  useEffect(() => {
    if (driveCallbackResult) router.replace("/dashboard");
  }, [driveCallbackResult, router]);

  const {
    sessions,
    activeSession,
    setActiveSessionId,
    questionsPracticed,
    quizHistory,
    saveStudyPack,
    recordQuiz,
    clearStudyData,
  } = useDashboardStudyData(user.id);

  // Chat conversations state
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [isLoadingConversations, setIsLoadingConversations] = useState(true);
  const [activeConversationId, setActiveConversationId] = useState<
    string | null
  >(null);
  const [difficulty, setDifficulty] = useState<DifficultyLevel>("Beginner");
  const [isSending, setIsSending] = useState(false);
  const streamControllerRef = useRef<AbortController | null>(null);
  const [isUploadingPdf, setIsUploadingPdf] = useState(false);
  const [ingestionStatus, setIngestionStatus] = useState<string | null>(null);
  const [ingestionJobId, setIngestionJobId] = useState<string | null>(null);
  const [ingestionJobDetails, setIngestionJobDetails] = useState<IngestionJobStatus | null>(null);
  const [loadedIngestionDocumentId, setLoadedIngestionDocumentId] = useState<string | null>(null);
  const [isRetryingIngestion, setIsRetryingIngestion] = useState(false);
  const [ingestionRetryError, setIngestionRetryError] = useState<string | null>(null);
  const [ingestionRetryNotice, setIngestionRetryNotice] = useState<string | null>(null);
  const retryingIngestionRef = useRef(false);
  const [isGeneratingPack, setIsGeneratingPack] = useState(false);
  const generatingPackRef = useRef(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const [studyDocuments, setStudyDocuments] = useState<StudyDocumentOption[]>([]);
  const [studyDocumentsUserId, setStudyDocumentsUserId] = useState<string | null>(null);
  const [loadedStudyDocumentsUserId, setLoadedStudyDocumentsUserId] = useState<string | null>(null);
  const selectedDocumentStorageKey = `edugenius_selected_document_v1_${user.id}`;
  const [selectedDocumentId, setSelectedDocumentId] = useState(() =>
    typeof window === "undefined"
      ? ""
      : window.localStorage.getItem(selectedDocumentStorageKey) ?? ""
  );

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

  // Load conversations from Supabase (with localStorage fallback)
  useEffect(() => {
    let active = true;
    loadUserConversations(user.id).then(({ conversations: loaded }) => {
      if (!active) return;
      setConversations(loaded);
      const savedId = window.localStorage.getItem(activeConversationStorageKey);
      setActiveConversationId(loaded.some((conv) => conv.id === savedId) ? savedId : loaded[0]?.id ?? null);
    }).finally(() => { if (active) setIsLoadingConversations(false); });
    return () => {
      active = false;
    };
  }, [user.id, activeConversationStorageKey]);

  useEffect(() => {
    try {
      if (activeConversationId) window.localStorage.setItem(activeConversationStorageKey, activeConversationId);
      else window.localStorage.removeItem(activeConversationStorageKey);
    } catch { /* Ignore storage errors */ }
  }, [activeConversationId, activeConversationStorageKey]);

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
  )
    ? selectedDocumentId
    : !selectedDocumentId && !isLoadingStudyDocuments
      ? visibleStudyDocuments[0]?.id ?? ""
      : "";
  const isLoadingIngestionJob = Boolean(
    activeSelectedDocumentId && loadedIngestionDocumentId !== activeSelectedDocumentId
  );

  const handleSelectStudyDocument = (documentId: string) => {
    setSelectedDocumentId(documentId);
    setLoadedIngestionDocumentId(null);
    setIngestionJobId(null);
    setIngestionJobDetails(null);
    setIngestionStatus(null);
    setIngestionRetryError(null);
    setIngestionRetryNotice(null);
    if (documentId) window.localStorage.setItem(selectedDocumentStorageKey, documentId);
    else window.localStorage.removeItem(selectedDocumentStorageKey);
  };

  useEffect(() => {
    let active = true;
    if (!activeSelectedDocumentId) {
      return () => {
        active = false;
      };
    }

    getLatestIngestionJobForDocumentApi(activeSelectedDocumentId)
      .then((job) => {
        if (!active) return;
        setIngestionJobDetails(job);
        setIngestionJobId(job?.id ?? null);
        setIngestionStatus(job?.status ?? null);
      })
      .catch((error) => {
        if (!active) return;
        setIngestionJobDetails(null);
        setIngestionJobId(null);
        setIngestionStatus(null);
        setIngestionRetryError(
          error instanceof Error ? error.message : "Could not load indexing status."
        );
      })
      .finally(() => {
      if (active) setLoadedIngestionDocumentId(activeSelectedDocumentId);
      });

    return () => {
      active = false;
    };
  }, [activeSelectedDocumentId]);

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
    try {
      await persistDeleteConversation(conversationId, user.id);
      setConversations((prev) => {
        const remaining = prev.filter((c) => c.id !== conversationId);
        if (activeConversationId === conversationId) setActiveConversationId(remaining[0]?.id ?? null);
        return remaining;
      });
    } catch (error) {
      setChatError(error instanceof Error ? error.message : "Could not delete conversation.");
    }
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
      await persistMessages(user.id, [userMsg = {
        id: generateUuid(), conversationId: targetConv.id, role: "user",
        content: text, createdAt: new Date().toISOString(),
      }]);
      const isFirstMessage = targetConv.messages.length === 0;
      const nextTitle =
        isFirstMessage && targetConv.title === "New Chat"
          ? deriveConversationTitle(text)
          : targetConv.title;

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
          sources = deduplicateSources(event.sources);
          setConversations((prev) => prev.map((c) =>
            c.id === targetConv!.id
              ? { ...c, messages: c.messages.map((m) =>
                  m.id === aiMsg!.id ? { ...m, sources } : m
                ) }
              : c
          ));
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
      const sourceSection = formatSourcesSection(sources);
      const finalContent = sourceSection ? `${streamedText}\n\n${sourceSection}` : streamedText;
      const completedSources = sources.length > 0 ? sources : undefined;
      const completedAt = new Date().toISOString();

      setConversations((prev) =>
        prev.map((c) =>
          c.id === targetConv!.id
            ? {
                ...c,
                title: nextTitle,
                updatedAt: completedAt,
                messages: c.messages.map((m) => m.id === aiMsg!.id
                  ? { ...m, content: finalContent, provider: provider || undefined, sources: completedSources, createdAt: completedAt }
                  : m),
              }
            : c
        )
      );

      await persistMessages(user.id, [{ ...aiMsg, content: finalContent, provider: provider || undefined, sources: completedSources, createdAt: completedAt }]);
      await persistConversationUpdate(targetConv.id, user.id, { title: nextTitle, updatedAt: completedAt });
    } catch (err) {
      if (targetConv && userMsg && aiMsg) {
        if (streamedText.trim()) {
          const sourceSection = formatSourcesSection(sources);
          const partialContent = sourceSection ? `${streamedText}\n\n${sourceSection}` : streamedText;
          const partial = {
            ...aiMsg,
            content: partialContent,
            provider: provider || undefined,
            sources: sources.length > 0 ? sources : undefined,
          };
          setConversations((prev) => prev.map((c) => c.id === targetConv!.id
            ? { ...c, messages: c.messages.map((m) => m.id === aiMsg!.id ? partial : m) }
            : c
          ));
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
    setIngestionRetryError(null);
    setIngestionRetryNotice(null);
    setIngestionJobId(null);
    setIsUploadingPdf(true);
    try {
      const data = await uploadPdfFile(file);
      setIngestionJobId(data.ingestion_job_id);
      setIngestionStatus(data.ingestion_status);
      void waitForIngestionJob(data.ingestion_job_id, (job) => {
        setIngestionJobDetails(job);
        setIngestionStatus(job.status);
        if (job.status === "completed") {
          handleSelectStudyDocument(job.document_id);
          void listStudyDocumentsApi().then(setStudyDocuments).catch(() => undefined);
        }
      }).catch(() => setIngestionStatus("status unavailable"));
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

      await persistMessages(user.id, [systemNotice]);
      await persistConversationUpdate(targetConv.id, user.id, {
        title: targetConv.messages.length === 0 ? cleanTitle : targetConv.title,
        contextText: data.extracted_text,
        attachmentName: data.filename,
        updatedAt: now,
      });
    } catch (err) {
      setChatError(
        err instanceof Error ? err.message : "Failed to extract PDF text."
      );
    } finally {
      setIsUploadingPdf(false);
    }
  };

  const handleRetryIngestion = async () => {
    if (!ingestionJobId || retryingIngestionRef.current) return;
    retryingIngestionRef.current = true;
    setIsRetryingIngestion(true);
    setIngestionRetryError(null);
    setIngestionRetryNotice(null);
    try {
      const job = await retryIngestionJobApi(ingestionJobId);
      setIngestionJobDetails(job);
      setIngestionStatus(job.status);
      setIngestionRetryNotice("Retry queued. Checking indexing status...");
      void waitForIngestionJob(ingestionJobId, (currentJob) => {
        setIngestionJobDetails(currentJob);
        setIngestionStatus(currentJob.status);
        if (currentJob.status === "completed") {
          setIngestionRetryNotice("PDF indexing completed successfully.");
        } else if (currentJob.status === "failed") {
          setIngestionRetryNotice("Indexing failed again. Review the job status before retrying.");
        }
        if (currentJob.status === "completed") {
          handleSelectStudyDocument(currentJob.document_id);
          void listStudyDocumentsApi().then(setStudyDocuments).catch(() => undefined);
        }
      }).catch(() => {
        setIngestionStatus("status unavailable");
        setIngestionRetryNotice("Retry was queued, but its current status is unavailable.");
      });
    } catch (error) {
      setIngestionRetryNotice(null);
      setIngestionRetryError(
        error instanceof Error ? error.message : "Could not retry PDF indexing."
      );
    } finally {
      retryingIngestionRef.current = false;
      setIsRetryingIngestion(false);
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
    saveStudyPack(studyPack, provider, packDifficulty, title, agentProviders);
    setActiveSection("dashboard");
    setDashboardTab("materials");
  };

  const handleGenerateStudyPackFromContext = async () => {
    if (!activeConversation?.contextText || generatingPackRef.current) return;
    generatingPackRef.current = true;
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
        formatSafeProviderError(err, "Study pack generation failed.")
      );
    } finally {
      generatingPackRef.current = false;
      setIsGeneratingPack(false);
    }
  };

  const openDashboardTab = (tab: DashboardSubTab) => {
    setDashboardTab(tab);
    setActiveSection("dashboard");
  };

  return (
    <ResponsiveLayout
      activeSection={activeSection}
      onSelectSection={setActiveSection}
      mobileDrawerOpen={mobileDrawerOpen}
      onToggleMobileDrawer={() => setMobileDrawerOpen((prev) => !prev)}
      onCloseMobileDrawer={() => setMobileDrawerOpen(false)}
      sidebarCollapsed={sidebarCollapsed}
      onToggleSidebar={() => setSidebarCollapsed((prev) => !prev)}
      backendOnline={backendOnline}
      user={{ fullName: user.fullName, email: user.email }}
      conversations={conversations}
      activeConversationId={activeConversationId}
      onNewChat={handleNewChat}
      onSelectConversation={handleSelectConversation}
      onRenameConversation={handleRenameConversation}
      onDeleteConversation={handleDeleteConversation}
      isLoadingConversations={isLoadingConversations}
      onLogout={handleLogout}
      isLoggingOut={isLoggingOut}
    >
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
          onSelectStudyDocument={handleSelectStudyDocument}
          isLoadingStudyDocuments={isLoadingStudyDocuments}
          isLoadingIngestionJob={isLoadingIngestionJob}
          ingestionJobDetails={ingestionJobDetails}
          hasStudyPack={Boolean(activeSession)}
          isSending={isSending}
          isUploadingPdf={isUploadingPdf}
          ingestionStatus={ingestionStatus}
          ingestionJobId={ingestionJobId}
          isRetryingIngestion={isRetryingIngestion}
          ingestionRetryError={ingestionRetryError}
          ingestionRetryNotice={ingestionRetryNotice}
          onRetryIngestion={handleRetryIngestion}
          isGeneratingPack={isGeneratingPack}
          errorMessage={chatError}
        />
      )}

      {activeSection === "dashboard" && (
        <DashboardWorkspace
          userName={user.fullName}
          tab={dashboardTab}
          onChangeTab={setDashboardTab}
          sessions={sessions}
          activeSession={activeSession}
          questionsPracticed={questionsPracticed}
          quizHistory={quizHistory}
          conversations={conversations}
          studyDocuments={visibleStudyDocuments}
          onSelectSession={setActiveSessionId}
          onOpenConversation={(id) => {
            handleSelectConversation(id);
            setActiveSection("chat");
          }}
          onUploadPdf={() => setActiveSection("chat")}
          onStudyPackGenerated={handleStudyPackGenerated}
          onQuizSubmitted={recordQuiz}
        />
      )}

      {activeSection === "plugins" && <PluginsView />}

      {activeSection === "settings" && (
        <div className="mx-auto max-w-4xl space-y-6 px-4 py-6 sm:px-8">
          <div>
            <h1 className="text-2xl font-bold text-ink">
              Settings
            </h1>
            <p className="mt-1 text-sm text-muted">
              Manage your profile, appearance, notifications, integrations, and
              AI backend status.
            </p>
          </div>
          <SettingsView
            health={health}
            backendOnline={backendOnline}
            onRefreshHealth={refreshHealth}
            user={user}
            conversations={conversations}
            onClearLocalData={clearStudyData}
            onOpenPlugins={() => setActiveSection("plugins")}
            onLogout={handleLogout}
            isLoggingOut={isLoggingOut}
          />
        </div>
      )}
    </ResponsiveLayout>
  );
}
