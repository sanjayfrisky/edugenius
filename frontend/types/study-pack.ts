export type DifficultyLevel = "Beginner" | "Intermediate" | "Advanced";

export interface SummarySubheading {
  title: string;
  points: string[];
}

export interface SummarySection {
  heading: string;
  overview: string;
  subheadings: SummarySubheading[];
}

export interface MCQItem {
  question: string;
  options: Record<string, string>;
  answer: string;
  explanation: string;
}

export interface ShortQuestionItem {
  question: string;
  answer: string;
}

export interface GlossaryItem {
  term: string;
  definition: string;
}

export interface StudyPack {
  summary: string[];
  sections?: SummarySection[];
  mcqs: MCQItem[];
  short_questions: ShortQuestionItem[];
  glossary: GlossaryItem[];
  study_order: string[];
}

export interface AgentProviders {
  summary_agent?: string;
  question_agent?: string;
  mcq_agent?: string;
  short_qa_agent?: string;
}

export interface ChatMessage {
  id: string;
  conversationId: string;
  role: "user" | "assistant";
  content: string;
  provider?: string;
  sources?: RAGSource[];
  attachmentName?: string;
  createdAt: string;
}

export interface Conversation {
  id: string;
  userId: string;
  title: string;
  contextText?: string;
  attachmentName?: string;
  createdAt: string;
  updatedAt: string;
  messages: ChatMessage[];
}

export interface ChatResponse {
  answer: string;
  provider: string;
}

export interface RAGSource {
  source_id: string;
  chunk_id: string;
  document_id: string;
  document_name: string;
  page_number: number | null;
  similarity: number;
  supporting_text?: string | null;
  content?: string | null;
}

export interface RAGResponse {
  answer: string;
  provider: string;
  sources: RAGSource[];
  retrieved_chunks: Array<{
    chunk_id: string;
    document_id: string;
    user_id: string;
    chunk_index: number;
    content: string;
    page_number: number | null;
    metadata: Record<string, unknown>;
    content_hash: string;
    similarity: number;
  }>;
}

export interface QuizAttemptRecord {
  id: string;
  title: string;
  score: number;
  total: number;
  percentage: number;
  difficulty?: DifficultyLevel;
  weakTopics: string[];
  strongTopics: string[];
  submittedAt: string;
}

export interface StudyDocumentOption {
  id: string;
  name: string;
  createdAt?: string;
}

export interface GenerateStudyPackResponse {
  study_pack: StudyPack;
  provider: string;
  agent_providers?: AgentProviders;
}

export interface UploadPdfResponse {
  extracted_text: string;
  filename: string;
  character_count: number;
  document_id: string;
  ingestion_job_id: string;
  ingestion_status: string;
}

export interface IngestionJobStatus {
  id: string;
  document_id: string;
  status: "pending" | "processing" | "completed" | "failed" | string;
  total_chunks: number;
  processed_chunks: number;
  failed_chunks: number;
  error_message?: string | null;
  current_stage?: string | null;
  failed_stage?: string | null;
  error_category?: string | null;
  diagnostic_message?: string | null;
}

export interface HealthResponse {
  status: string;
  configured_providers: string[];
}

export interface SavedStudySession {
  id: string;
  title: string;
  difficulty: DifficultyLevel;
  provider: string;
  agentProviders?: AgentProviders;
  createdAt: string;
  studyPack: StudyPack;
}
