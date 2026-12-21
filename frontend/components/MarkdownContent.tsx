"use client";

import React, { useState } from "react";
import { Check, ChevronDown, Copy, FileText } from "lucide-react";
import {
  deduplicateSources,
  extractSourcesSection,
  tokenizeInlineCitations,
  type CitationSource,
} from "@/lib/citations";

function CodeBlock({
  code,
  language,
}: {
  code: string;
  language?: string;
}) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Ignore clipboard permission errors
    }
  };

  return (
    <div className="my-3 overflow-hidden rounded-xl border border-line bg-secondary">
      <div className="flex items-center justify-between border-b border-line px-3 py-1.5 text-xs text-muted">
        <span className="font-mono">{language || "code"}</span>
        <button
          type="button"
          onClick={handleCopy}
          aria-label="Copy code"
          className="inline-flex items-center gap-1 rounded-lg px-2 py-0.5 text-xs font-medium text-muted transition duration-150 hover:bg-card hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        >
          {copied ? (
            <>
              <Check className="h-3.5 w-3.5 text-accent-ink" />
              <span className="text-accent-ink">Copied</span>
            </>
          ) : (
            <>
              <Copy className="h-3.5 w-3.5" />
              <span>Copy</span>
            </>
          )}
        </button>
      </div>
      <pre className="overflow-x-auto p-3.5 font-mono text-xs leading-relaxed text-ink">
        <code data-language={language || undefined}>{code}</code>
      </pre>
    </div>
  );
}

function renderInline(
  text: string,
  keyPrefix: string,
  sources: readonly CitationSource[],
  expandedSourceId: string | null,
  onToggleSource: (sourceId: string) => void
): React.ReactNode[] {
  const pattern = /(`[^`]+`|\*\*[^*]+\*\*|__[^_]+__|~~[^~]+~~|\*[^*]+\*|\[[^\]]+\]\(https?:\/\/[^)]+\))/g;
  const nodes: React.ReactNode[] = [];
  let cursor = 0;
  let match: RegExpExecArray | null;

  const appendText = (value: string, key: string) => {
    tokenizeInlineCitations(value, sources).forEach((part, index) => {
      if (part.type === "text") {
        nodes.push(part.value);
        return;
      }
      const source = part.source;
      const number = source.source_id.replace(/^S/i, "");
      const isExpanded = expandedSourceId === source.source_id;
      nodes.push(
        <span key={`${key}-citation-${index}`} className="relative inline-flex align-baseline">
          <button
            type="button"
            aria-label={`Source ${number}`}
            aria-expanded={isExpanded}
            onClick={() => onToggleSource(source.source_id)}
            className="mx-0.5 inline-flex items-center rounded-full bg-accent px-2 py-0.5 align-baseline text-[0.72em] font-semibold leading-tight text-on-primary transition duration-150 hover:bg-accent-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            {number}
          </button>
          {isExpanded && <SourceDetails source={source} popover />}
        </span>
      );
    });
  };

  while ((match = pattern.exec(text)) !== null) {
    if (match.index > cursor) appendText(text.slice(cursor, match.index), `${keyPrefix}-${cursor}`);
    const token = match[0];
    const key = `${keyPrefix}-${match.index}`;
    if (token.startsWith("`")) nodes.push(<code key={key} className="rounded bg-secondary px-1.5 py-0.5 font-mono text-[0.88em] text-accent-ink">{token.slice(1, -1)}</code>);
    else if (token.startsWith("**") || token.startsWith("__")) nodes.push(<strong key={key}>{renderInline(token.slice(2, -2), key, sources, expandedSourceId, onToggleSource)}</strong>);
    else if (token.startsWith("~~")) nodes.push(<del key={key}>{renderInline(token.slice(2, -2), key, sources, expandedSourceId, onToggleSource)}</del>);
    else if (token.startsWith("*")) nodes.push(<em key={key}>{renderInline(token.slice(1, -1), key, sources, expandedSourceId, onToggleSource)}</em>);
    else {
      const link = token.match(/^\[([^\]]+)\]\((https?:\/\/[^)]+)\)$/);
      if (link) nodes.push(<a key={key} href={link[2]} target="_blank" rel="noreferrer noopener" className="font-medium text-accent-ink underline hover:opacity-80">{renderInline(link[1], key, sources, expandedSourceId, onToggleSource)}</a>);
    }
    cursor = match.index + token.length;
  }
  if (cursor < text.length) appendText(text.slice(cursor), `${keyPrefix}-${cursor}`);
  return nodes;
}

function SourceDetails({ source, popover = false }: { source: CitationSource; popover?: boolean }) {
  const supportingText = source.supporting_text || source.content;
  return (
    <span
      role="region"
      aria-label={`Source details: ${source.document_name}`}
      className={`${popover ? "absolute left-0 top-full z-30 mt-2 block w-72 max-w-[82vw] shadow-lg" : "mt-2 block"} rounded-xl border border-line bg-card p-3 text-left text-xs text-ink`}
    >
      <span className="flex items-center gap-1.5 font-semibold">
        <FileText className="h-3.5 w-3.5 shrink-0 text-accent-ink" />
        <span className="break-words">{source.document_name || "Source details unavailable"}</span>
      </span>
      {source.page_number != null && (
        <span className="mt-1 block text-muted">Page {source.page_number}</span>
      )}
      {supportingText && (
        <span className="mt-2 block max-h-32 overflow-y-auto whitespace-pre-wrap break-words border-t border-line pt-2 text-muted">
          {supportingText}
        </span>
      )}
    </span>
  );
}

function deduplicateByFileAndPage(sources: readonly CitationSource[]): CitationSource[] {
  const byId = deduplicateSources(sources);
  const seen = new Set<string>();
  const unique: CitationSource[] = [];
  for (const source of byId) {
    const fileKey = `${(source.document_name || "").trim().toLowerCase()}::${source.page_number ?? ""}`;
    if (seen.has(fileKey)) continue;
    seen.add(fileKey);
    unique.push(source);
  }
  return unique;
}

function splitTableRow(line: string): string[] {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim());
}

export default function MarkdownContent({
  content,
  sources = [],
}: {
  content: string;
  sources?: readonly CitationSource[];
}) {
  const [expandedSourceId, setExpandedSourceId] = useState<string | null>(null);
  const [sourcesOpen, setSourcesOpen] = useState(true);
  const parsed = extractSourcesSection(content);
  const allSources = deduplicateSources([...sources, ...parsed.sources]);
  const chipSources = deduplicateByFileAndPage(allSources);
  const activeSource = chipSources.find((s) => s.source_id === expandedSourceId) ?? null;

  const toggleSource = (sourceId: string) => {
    setExpandedSourceId((current) => (current === sourceId ? null : sourceId));
  };

  const lines = parsed.body.split("\n");
  const blocks: React.ReactNode[] = [];
  let index = 0;
  let key = 0;

  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) { index += 1; continue; }

    if (line.trim().startsWith("```")) {
      const language = line.trim().slice(3).trim();
      index += 1;
      const code: string[] = [];
      while (index < lines.length && !lines[index].trim().startsWith("```")) code.push(lines[index++]);
      if (index < lines.length) index += 1;
      blocks.push(<CodeBlock key={key++} code={code.join("\n")} language={language || undefined} />);
      continue;
    }

    if (line.includes("|") && index + 1 < lines.length && /^\s*\|?\s*:?-{3,}/.test(lines[index + 1])) {
      const headers = splitTableRow(line);
      index += 2;
      const rows: string[][] = [];
      while (index < lines.length && lines[index].includes("|") && lines[index].trim()) rows.push(splitTableRow(lines[index++]));
      blocks.push(
        <div key={key++} className="my-3 overflow-x-auto rounded-xl border border-line">
          <table className="min-w-full border-collapse text-left text-sm">
            <thead>
              <tr>
                {headers.map((cell, i) => (
                  <th key={i} className="border-b border-line bg-secondary px-3 py-2 font-semibold text-ink">
                    {renderInline(cell, `th-${key}-${i}`, allSources, expandedSourceId, toggleSource)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, ri) => (
                <tr key={ri} className="border-b border-line last:border-b-0">
                  {headers.map((_, ci) => (
                    <td key={ci} className="px-3 py-2">
                      {renderInline(row[ci] ?? "", `td-${key}-${ri}-${ci}`, allSources, expandedSourceId, toggleSource)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    const heading = line.match(/^(#{1,6})\s+(.+)$/);
    if (heading) {
      const level = heading[1].length;
      const Heading = [`h1`, `h2`, `h3`, `h4`, `h5`, `h6`][level - 1] as React.ElementType;
      blocks.push(<Heading key={key++} className="my-2.5 font-semibold text-ink">{renderInline(heading[2], `heading-${key}`, allSources, expandedSourceId, toggleSource)}</Heading>);
      index += 1;
      continue;
    }

    const listMatch = line.match(/^\s*([-*+] |\d+\. )/);
    if (listMatch) {
      const ordered = /^\s*\d+\./.test(line);
      const items: string[] = [];
      while (index < lines.length && /^\s*([-*+] |\d+\. )/.test(lines[index])) {
        items.push(lines[index++].replace(/^\s*(?:[-*+] |\d+\. )/, ""));
      }
      const List = ordered ? "ol" : "ul";
      blocks.push(<List key={key++} className={`my-2 space-y-1.5 pl-5 ${ordered ? "list-decimal" : "list-disc"}`}>{items.map((item, i) => <li key={i}>{renderInline(item, `list-${key}-${i}`, allSources, expandedSourceId, toggleSource)}</li>)}</List>);
      continue;
    }

    if (line.startsWith("> ")) {
      const quote: string[] = [];
      while (index < lines.length && lines[index].startsWith("> ")) quote.push(lines[index++].slice(2));
      blocks.push(<blockquote key={key++} className="my-2 border-l-2 border-accent pl-3 text-muted">{quote.map((part, i) => <div key={i}>{renderInline(part, `quote-${key}-${i}`, allSources, expandedSourceId, toggleSource)}</div>)}</blockquote>);
      continue;
    }

    const paragraph: string[] = [];
    while (index < lines.length && lines[index].trim() && !/^(#{1,6}\s|```|> )/.test(lines[index]) && !/^\s*([-*+] |\d+\. )/.test(lines[index])) paragraph.push(lines[index++]);
    blocks.push(<p key={key++} className="my-1.5 whitespace-pre-wrap">{renderInline(paragraph.join("\n"), `paragraph-${key}`, allSources, expandedSourceId, toggleSource)}</p>);
  }

  return (
    <div className="break-words">
      {blocks}
      {chipSources.length > 0 && (
        <section aria-label="Sources" className="mt-4 border-t border-line pt-3">
          <button
            type="button"
            onClick={() => setSourcesOpen((prev) => !prev)}
            aria-expanded={sourcesOpen}
            className="inline-flex items-center gap-1.5 rounded-lg text-xs font-semibold text-muted transition duration-150 hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            <ChevronDown
              className={`h-3.5 w-3.5 transition-transform duration-150 ${
                sourcesOpen ? "" : "-rotate-90"
              }`}
            />
            <span>
              {chipSources.length} {chipSources.length === 1 ? "source" : "sources"}
            </span>
          </button>

          {sourcesOpen && (
            <div className="mt-2 space-y-2">
              <div className="flex flex-wrap gap-2">
                {chipSources.map((source) => {
                  const number = source.source_id.replace(/^S/i, "");
                  const isExpanded = expandedSourceId === source.source_id;
                  return (
                    <button
                      key={source.source_id}
                      type="button"
                      aria-label={`Show Source ${number}: ${source.document_name}`}
                      aria-expanded={isExpanded}
                      onClick={() => toggleSource(source.source_id)}
                      className={`inline-flex max-w-full items-center gap-2 rounded-lg border px-2.5 py-1 text-left text-xs transition duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                        isExpanded
                          ? "border-accent bg-accent-tint text-ink"
                          : "border-line bg-secondary text-ink hover:border-accent"
                      }`}
                    >
                      <span className="inline-flex h-4 min-w-4 shrink-0 items-center justify-center rounded bg-accent px-1 text-[10px] font-bold text-on-primary">
                        {number}
                      </span>
                      <span className="max-w-[180px] truncate font-medium">
                        {source.document_name || "Source details unavailable"}
                      </span>
                      {source.page_number != null && (
                        <span className="shrink-0 text-[11px] text-muted">
                          p. {source.page_number}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
              {activeSource && <SourceDetails source={activeSource} />}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
