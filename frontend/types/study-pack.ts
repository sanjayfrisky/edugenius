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
