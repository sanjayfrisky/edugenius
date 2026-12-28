import { createClient } from "@/lib/supabase/client";
import {
  ChatResponse,
  DifficultyLevel,
  GenerateStudyPackResponse,
  HealthResponse,
  IngestionJobStatus,
  RAGResponse,
  StudyPack,
  StudyDocumentOption,
  UploadPdfResponse,
} from "@/types/study-pack";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");

function getApiBaseUrl(): string {
  if (!API_BASE_URL) {
    throw new Error("NEXT_PUBLIC_API_URL is not configured for the frontend.");
  }
  return API_BASE_URL;
}

const SAFE_PROVIDER_UNAVAILABLE_MESSAGE =
  "AI providers are temporarily unavailable. Your uploaded document is safe. Please try again when a provider becomes available.";

export function formatSafeProviderError(
  error: unknown,
  fallbackMessage = "Request failed. Please try again."
): string {
  const raw = error instanceof Error ? error.message : String(error ?? "");
  const lowered = raw.toLowerCase();
  if (
    lowered.includes("all configured ai providers failed") ||
    lowered.includes("daily_quota") ||
    lowered.includes("rate_limit") ||
    lowered.includes("queue timed out") ||
    lowered.includes("temporarily unavailable") ||
    lowered.includes("provider_unavailable")
  ) {
    const resetMatch = raw.match(/Earliest provider reset:\s*([^\n]+)/i);
    return resetMatch
      ? `${SAFE_PROVIDER_UNAVAILABLE_MESSAGE} (Next reset: ${resetMatch[1].trim()})`
      : SAFE_PROVIDER_UNAVAILABLE_MESSAGE;
  }
  return raw || fallbackMessage;
}

async function getAuthHeaders(): Promise<Record<string, string>> {
  const supabase = createClient();
  const {
    data: { session },
  } = await supabase.auth.getSession();

  if (!session?.access_token) {
    throw new Error("Your session has expired. Please sign in again.");
  }

  return {
    Authorization: `Bearer ${session.access_token}`,
  };
}

async function parseErrorMessage(response: Response): Promise<string> {
  if (response.status === 401) {
    return "Unauthorized: your session is missing or expired. Please sign in again.";
  }

  try {
    const data = await response.json();
    if (typeof data?.detail === "string") {
      return data.detail;
    }
    if (Array.isArray(data?.detail) && data.detail[0]?.msg) {
      return data.detail[0].msg;
    }
  } catch {
    // Fallback to status text if body is not JSON
  }
  return `Request failed with status ${response.status}`;
}

export async function checkBackendHealth(): Promise<HealthResponse> {
  const response = await fetch(`${API_BASE_URL}/api/health`, {
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(await parseErrorMessage(response));
  }
  return response.json();
}

export async function uploadPdfFile(file: File): Promise<UploadPdfResponse> {
  const authHeaders = await getAuthHeaders();
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(`${API_BASE_URL}/api/upload-pdf`, {
    method: "POST",
    headers: authHeaders,
    body: formData,
  });

  if (!response.ok) {
    throw new Error(await parseErrorMessage(response));
  }

  return response.json();
}

export async function getIngestionJobStatusApi(jobId: string): Promise<IngestionJobStatus> {
  const authHeaders = await getAuthHeaders();
  const response = await fetch(`${API_BASE_URL}/api/ingestion/jobs/${encodeURIComponent(jobId)}`, {
    headers: authHeaders,
    cache: "no-store",
  });
  if (!response.ok) throw new Error(await parseErrorMessage(response));
  return response.json();
}

export async function getLatestIngestionJobForDocumentApi(
  documentId: string
): Promise<IngestionJobStatus | null> {
  const authHeaders = await getAuthHeaders();
  const response = await fetch(
    `${API_BASE_URL}/api/ingestion/documents/${encodeURIComponent(documentId)}/latest-job`,
    { headers: authHeaders, cache: "no-store" }
  );
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(await parseErrorMessage(response));
  return response.json();
}

export async function retryIngestionJobApi(jobId: string): Promise<IngestionJobStatus> {
  const authHeaders = await getAuthHeaders();
  const response = await fetch(
    `${API_BASE_URL}/api/ingestion/retry/${encodeURIComponent(jobId)}`,
    { method: "POST", headers: authHeaders }
  );
  if (!response.ok) throw new Error(await parseErrorMessage(response));
  return response.json();
}

export async function waitForIngestionJob(
  jobId: string,
  onUpdate: (status: IngestionJobStatus) => void,
  maxChecks = 30
): Promise<IngestionJobStatus | null> {
  for (let check = 0; check < maxChecks; check += 1) {
    const status = await getIngestionJobStatusApi(jobId);
    onUpdate(status);
    if (status.status === "completed" || status.status === "failed") return status;
    await new Promise((resolve) => window.setTimeout(resolve, 2000));
  }
  return null;
}

export async function generateStudyPackApi(
  lectureText: string,
  difficulty: DifficultyLevel,
  options?: {
    signal?: AbortSignal;
    onStreamEvent?: (event: AIStreamEvent) => void;
  }
): Promise<GenerateStudyPackResponse> {
  const authHeaders = await getAuthHeaders();
  if (options?.onStreamEvent) {
    const streamResponse = await fetch(`${API_BASE_URL}/api/generate-study-pack`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders },
      body: JSON.stringify({ lecture_text: lectureText, difficulty, stream: true }),
      signal: options.signal,
    });
    let finalResponse: GenerateStudyPackResponse | undefined;
    await consumeAIEventStream(
      streamResponse,
      options.signal ?? new AbortController().signal,
      (event) => {
        if (event.type === "final") finalResponse = event.response;
        options.onStreamEvent?.(event);
      }
    );
    if (!finalResponse) throw new Error("The study-pack stream ended without a final result.");
    return finalResponse;
  }

  const response = await fetch(`${API_BASE_URL}/api/generate-study-pack`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...authHeaders,
    },
    body: JSON.stringify({
      lecture_text: lectureText,
      difficulty,
    }),
  });

  if (!response.ok) {
    throw new Error(await parseErrorMessage(response));
  }

  return response.json();
}

async function downloadExportFile(
  endpoint: string,
  studyPack: StudyPack,
  fallbackFilename: string
): Promise<void> {
  const authHeaders = await getAuthHeaders();
  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...authHeaders,
    },
    body: JSON.stringify(studyPack),
  });

  if (!response.ok) {
    throw new Error(await parseErrorMessage(response));
  }

  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = fallbackFilename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export async function sendChatMessageApi(
  question: string,
  context: string = "",
  difficulty: DifficultyLevel = "Beginner"
): Promise<ChatResponse> {
  const authHeaders = await getAuthHeaders();
  const response = await fetch(`${API_BASE_URL}/api/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...authHeaders,
    },
    body: JSON.stringify({
      question,
      context,
      difficulty,
    }),
  });

  if (!response.ok) {
    throw new Error(await parseErrorMessage(response));
  }

  return response.json();
}

export interface AIStreamEvent {
  type: string;
  provider?: string;
  content?: string;
  sources?: RAGResponse["sources"];
  error?: string;
  agent?: string;
  attempt?: number;
  response?: GenerateStudyPackResponse;
}

async function consumeAIEventStream(
  response: Response,
  signal: AbortSignal,
  onEvent: (event: AIStreamEvent) => void
): Promise<void> {
  if (!response.ok) throw new Error(await parseErrorMessage(response));
  if (!response.body) throw new Error("The server did not provide a response stream.");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let pending = "";
  let sawDone = false;

  const dispatch = (frame: string) => {
    const data = frame
      .split("\n")
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice(5).trimStart())
      .join("\n");
    if (!data) return;
    const event = JSON.parse(data) as AIStreamEvent;
    if (event.type === "error") throw new Error(event.error || "The AI response failed.");
    if (event.type === "done") sawDone = true;
    onEvent(event);
  };

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      pending += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
      const frames = pending.split("\n\n");
      pending = frames.pop() ?? "";
      for (const frame of frames) dispatch(frame);
    }
    pending += decoder.decode();
    if (pending.trim()) dispatch(pending);
    if (!sawDone && !signal.aborted) {
      throw new Error("The response stream ended before completion.");
    }
  } catch (error) {
    if (signal.aborted) {
      try {
        await reader.cancel();
      } catch {
        // The fetch abort may already have closed the stream.
      }
    }
    if (!signal.aborted) throw error;
  } finally {
    reader.releaseLock();
  }
}

export async function streamChatMessageApi(
  question: string,
  context: string,
  difficulty: DifficultyLevel,
  signal: AbortSignal,
  onEvent: (event: AIStreamEvent) => void
): Promise<void> {
  const authHeaders = await getAuthHeaders();
  const response = await fetch(`${API_BASE_URL}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders },
    body: JSON.stringify({ question, context, difficulty, stream: true }),
    signal,
  });
  await consumeAIEventStream(response, signal, onEvent);
}

export async function askRagQuestionApi(
  question: string,
  documentId: string | null,
  difficulty: DifficultyLevel,
  topK = 5
): Promise<RAGResponse> {
  const authHeaders = await getAuthHeaders();
  const response = await fetch(`${API_BASE_URL}/api/rag/ask`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...authHeaders,
    },
    body: JSON.stringify({
      question,
      document_id: documentId,
      difficulty,
      top_k: topK,
    }),
  });

  if (!response.ok) {
    throw new Error(await parseErrorMessage(response));
  }
  return response.json();
}

export async function streamRagQuestionApi(
  question: string,
  documentId: string | null,
  difficulty: DifficultyLevel,
  signal: AbortSignal,
  onEvent: (event: AIStreamEvent) => void,
  topK = 5
): Promise<void> {
  const authHeaders = await getAuthHeaders();
  const response = await fetch(`${API_BASE_URL}/api/rag/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders },
    body: JSON.stringify({
      question,
      document_id: documentId,
      difficulty,
      top_k: topK,
      stream: true,
    }),
    signal,
  });
  await consumeAIEventStream(response, signal, onEvent);
}

export async function listStudyDocumentsApi(): Promise<StudyDocumentOption[]> {
  const supabase = createClient();
  const {
    data: { user },
    error: authError,
  } = await supabase.auth.getUser();
  if (authError || !user) {
    throw new Error("Your session has expired. Please sign in again.");
  }

  const { data, error } = await supabase
    .from("study_documents")
    .select("*")
    .eq("user_id", user.id)
    .order("created_at", { ascending: false });

  if (error) {
    throw new Error("Could not load your uploaded study documents.");
  }

  return (data ?? []).flatMap((row) => {
    const record = row as Record<string, unknown>;
    if (typeof record.id !== "string") return [];
    const displayName =
      (typeof record.title === "string" && record.title.trim()) ||
      (typeof record.file_name === "string" && record.file_name.trim()) ||
      (typeof record.filename === "string" && record.filename.trim()) ||
      "Untitled study document";
    return [{
      id: record.id,
      name: displayName,
      createdAt: typeof record.created_at === "string" ? record.created_at : undefined,
    }];
  });
}

export function exportStudyGuidePdf(studyPack: StudyPack): Promise<void> {
  return downloadExportFile(
    "/api/export/pdf",
    studyPack,
    "edugenius_study_guide.pdf"
  );
}

export function exportMcqsCsv(studyPack: StudyPack): Promise<void> {
  return downloadExportFile("/api/export/csv", studyPack, "edugenius_mcqs.csv");
}

export function exportShortAnswersTxt(studyPack: StudyPack): Promise<void> {
  return downloadExportFile(
    "/api/export/txt",
    studyPack,
    "edugenius_short_answers.txt"
  );
}

export async function getGoogleDriveStatusApi(): Promise<{
  connected: boolean;
}> {
  const authHeaders = await getAuthHeaders();
  const response = await fetch(`${getApiBaseUrl()}/api/google-drive/status`, {
    headers: authHeaders,
  });
  if (!response.ok) {
    throw new Error(await parseErrorMessage(response));
  }
  return response.json();
}

export async function connectGoogleDriveApi(): Promise<{
  authorization_url: string;
}> {
  const authHeaders = await getAuthHeaders();
  const response = await fetch(`${getApiBaseUrl()}/api/google-drive/connect`, {
    method: "POST",
    credentials: "include",
    headers: authHeaders,
  });
  if (!response.ok) {
    throw new Error(await parseErrorMessage(response));
  }
  const data = (await response.json()) as { authorization_url?: string };
  if (!data.authorization_url) {
    throw new Error("Could not start Google Drive connection.");
  }
  return { authorization_url: data.authorization_url };
}

export async function disconnectGoogleDriveApi(): Promise<{
  connected: boolean;
  google_revocation_confirmed?: boolean;
}> {
  const authHeaders = await getAuthHeaders();
  const response = await fetch(
    `${getApiBaseUrl()}/api/google-drive/disconnect`,
    {
      method: "POST",
      headers: authHeaders,
    }
  );
  if (!response.ok) {
    throw new Error(await parseErrorMessage(response));
  }
  return response.json();
}
