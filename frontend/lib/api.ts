import { createClient } from "@/lib/supabase/client";
import {
  DifficultyLevel,
  GenerateStudyPackResponse,
  HealthResponse,
  StudyPack,
  UploadPdfResponse,
} from "@/types/study-pack";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://127.0.0.1:8000";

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

export async function generateStudyPackApi(
  lectureText: string,
  difficulty: DifficultyLevel
): Promise<GenerateStudyPackResponse> {
  const authHeaders = await getAuthHeaders();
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
