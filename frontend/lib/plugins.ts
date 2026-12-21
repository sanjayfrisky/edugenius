export type PluginCategory = "All" | "Study Tools" | "Cloud Storage" | "Productivity";

export type PluginConnectionStatus = "connected" | "disconnected";

export interface PluginDefinition {
  id: string;
  name: string;
  description: string;
  category: Exclude<PluginCategory, "All">;
  iconName: "layers" | "clipboard-check" | "sparkles" | "book-open" | "hard-drive" | "file-text" | "calendar";
  status: PluginConnectionStatus;
  /** True only when backed by a real working feature or endpoint. */
  isIntegrationAvailable: boolean;
  setupHint: string;
}

export const PLUGIN_CATEGORIES: PluginCategory[] = [
  "All",
  "Study Tools",
  "Cloud Storage",
  "Productivity",
];

export const INITIAL_PLUGINS: PluginDefinition[] = [
  {
    id: "flashcards",
    name: "Flashcards",
    description:
      "Spaced-repetition deck builder generated from your indexed lecture PDFs.",
    category: "Study Tools",
    iconName: "layers",
    status: "disconnected",
    isIntegrationAvailable: false,
    setupHint: "Dedicated Flashcards deck persistence is Coming Soon.",
  },
  {
    id: "quiz-generator",
    name: "Quiz Generator",
    description:
      "Generates 20 interactive MCQs with instant scoring and grounded explanations.",
    category: "Study Tools",
    iconName: "clipboard-check",
    status: "connected",
    isIntegrationAvailable: true,
    setupHint: "Active via the EduGenius Study Pack & Quiz pipeline.",
  },
  {
    id: "summarizer",
    name: "Summarizer",
    description:
      "Creates structured section notes, key takeaways, and suggested study order.",
    category: "Study Tools",
    iconName: "sparkles",
    status: "connected",
    isIntegrationAvailable: true,
    setupHint: "Active via the EduGenius Summary Notes Agent.",
  },
  {
    id: "glossary-generator",
    name: "Glossary Generator",
    description:
      "Extracts domain terminology and clear definitions grounded in your PDFs.",
    category: "Study Tools",
    iconName: "book-open",
    status: "connected",
    isIntegrationAvailable: true,
    setupHint: "Active via the EduGenius Study Pack glossary builder.",
  },
  {
    id: "google-drive",
    name: "Google Drive",
    description:
      "Import lecture PDFs and syllabus documents directly from Google Drive.",
    category: "Cloud Storage",
    iconName: "hard-drive",
    status: "disconnected",
    isIntegrationAvailable: false,
    setupHint: "Coming Soon: awaiting backend Google Drive OAuth connector.",
  },
  {
    id: "notion",
    name: "Notion",
    description:
      "Export generated study guides, summaries, and glossaries to Notion.",
    category: "Productivity",
    iconName: "file-text",
    status: "disconnected",
    isIntegrationAvailable: false,
    setupHint: "Coming Soon: awaiting backend Notion OAuth integration.",
  },
];
