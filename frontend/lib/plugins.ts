export type PluginCategory = "All" | "Cloud Storage" | "Productivity";

export type PluginConnectionStatus = "connected" | "disconnected";

export interface PluginDefinition {
  id: string;
  name: string;
  description: string;
  category: Exclude<PluginCategory, "All">;
  iconName: "hard-drive" | "file-text" | "calendar";
  status: PluginConnectionStatus;
  /** True only when a real backend OAuth/API integration endpoint is wired. */
  isIntegrationAvailable: boolean;
  setupHint: string;
}

export const PLUGIN_CATEGORIES: PluginCategory[] = [
  "All",
  "Cloud Storage",
  "Productivity",
];

export const INITIAL_PLUGINS: PluginDefinition[] = [
  {
    id: "google-drive",
    name: "Google Drive",
    description:
      "Import lecture PDFs and syllabus documents directly from Google Drive.",
    category: "Cloud Storage",
    iconName: "hard-drive",
    status: "disconnected",
    isIntegrationAvailable: false,
    setupHint:
      "Google Drive OAuth connector is prepared in the plugin registry and awaiting backend OAuth credentials.",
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
    setupHint:
      "Notion API sync is not yet enabled on the backend. Connect your Notion OAuth app when ready.",
  },
  {
    id: "google-calendar",
    name: "Google Calendar",
    description:
      "Schedule suggested study milestones and revision sessions.",
    category: "Productivity",
    iconName: "calendar",
    status: "disconnected",
    isIntegrationAvailable: false,
    setupHint:
      "Google Calendar scheduling requires backend OAuth scopes before connecting.",
  },
];
