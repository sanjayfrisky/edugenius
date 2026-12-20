export interface CitationSource {
  source_id: string;
  document_name: string;
  page_number?: number | null;
  supporting_text?: string | null;
  content?: string | null;
}

export type InlineCitationPart =
  | { type: "text"; value: string }
  | { type: "citation"; source: CitationSource };

export function deduplicateSources<T extends CitationSource>(sources: readonly T[]): T[] {
  const byId = new Map<string, T>();
  for (const source of sources) {
    const key = source.source_id.trim().toUpperCase();
    if (key && !byId.has(key)) byId.set(key, source);
  }
  return [...byId.values()];
}

export function formatSourcesSection(sources: readonly CitationSource[]): string {
  const unique = deduplicateSources(sources);
  if (unique.length === 0) return "";
  return [
    "Sources:",
    ...unique.map((source) =>
      `[${source.source_id}] ${source.document_name}${source.page_number != null ? ` — page ${source.page_number}` : ""}`
    ),
  ].join("\n");
}

export function tokenizeInlineCitations(
  text: string,
  sources: readonly CitationSource[]
): InlineCitationPart[] {
  const sourceById = new Map(
    deduplicateSources(sources).map((source) => [source.source_id.toUpperCase(), source])
  );
  const parts: InlineCitationPart[] = [];
  const pattern = /\[(S\d+)\]/gi;
  let cursor = 0;
  let match: RegExpExecArray | null;

  while ((match = pattern.exec(text)) !== null) {
    if (match.index > cursor) parts.push({ type: "text", value: text.slice(cursor, match.index) });
    const source = sourceById.get(match[1].toUpperCase());
    if (source) parts.push({ type: "citation", source });
    else parts.push({ type: "text", value: match[0] });
    cursor = match.index + match[0].length;
  }
  if (cursor < text.length) parts.push({ type: "text", value: text.slice(cursor) });
  return parts;
}

export function extractSourcesSection(content: string): {
  body: string;
  sources: CitationSource[];
} {
  const normalized = content.replace(/\r\n/g, "\n");
  const marker = /(?:^|\n\n)Sources:\s*\n((?:\[[Ss]\d+\].*(?:\n|$))+)\s*$/m.exec(normalized);
  if (!marker) return { body: normalized, sources: [] };

  const sourceLines = marker[1].split("\n").filter(Boolean);
  const sources = sourceLines.flatMap((line): CitationSource[] => {
    const parsed = line.match(/^\[(S\d+)\]\s+(.+?)(?:\s+— page (\d+))?\s*$/i);
    if (!parsed) return [];
    return [{
      source_id: parsed[1].toUpperCase(),
      document_name: parsed[2].trim(),
      page_number: parsed[3] ? Number(parsed[3]) : null,
    }];
  });
  if (sources.length === 0) return { body: normalized, sources: [] };

  return {
    body: normalized.slice(0, marker.index).trimEnd(),
    sources: deduplicateSources(sources),
  };
}
