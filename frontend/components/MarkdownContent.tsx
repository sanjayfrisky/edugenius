"use client";

import React from "react";

function renderInline(text: string, keyPrefix: string): React.ReactNode[] {
  const pattern = /(`[^`]+`|\*\*[^*]+\*\*|__[^_]+__|~~[^~]+~~|\*[^*]+\*|\[[^\]]+\]\(https?:\/\/[^)]+\))/g;
  const nodes: React.ReactNode[] = [];
  let cursor = 0;
  let match: RegExpExecArray | null;
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > cursor) nodes.push(text.slice(cursor, match.index));
    const token = match[0];
    const key = `${keyPrefix}-${match.index}`;
    if (token.startsWith("`")) nodes.push(<code key={key} className="rounded bg-secondary px-1.5 py-0.5 font-mono text-[0.88em] text-accent-ink">{token.slice(1, -1)}</code>);
    else if (token.startsWith("**") || token.startsWith("__")) nodes.push(<strong key={key}>{token.slice(2, -2)}</strong>);
    else if (token.startsWith("~~")) nodes.push(<del key={key}>{token.slice(2, -2)}</del>);
    else if (token.startsWith("*")) nodes.push(<em key={key}>{token.slice(1, -1)}</em>);
    else {
      const link = token.match(/^\[([^\]]+)\]\((https?:\/\/[^)]+)\)$/);
      if (link) nodes.push(<a key={key} href={link[2]} target="_blank" rel="noreferrer noopener" className="text-accent-ink underline hover:opacity-80">{link[1]}</a>);
    }
    cursor = match.index + token.length;
  }
  if (cursor < text.length) nodes.push(text.slice(cursor));
  return nodes;
}

function splitTableRow(line: string): string[] {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim());
}

export default function MarkdownContent({ content }: { content: string }) {
  const lines = content.replace(/\r\n/g, "\n").split("\n");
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
      blocks.push(<pre key={key++} className="my-2 overflow-x-auto rounded-xl border border-line bg-[#1B1F1D] p-3.5 text-xs text-[#F2F4F1]"><code data-language={language || undefined}>{code.join("\n")}</code></pre>);
      continue;
    }

    if (line.includes("|") && index + 1 < lines.length && /^\s*\|?\s*:?-{3,}/.test(lines[index + 1])) {
      const headers = splitTableRow(line);
      index += 2;
      const rows: string[][] = [];
      while (index < lines.length && lines[index].includes("|") && lines[index].trim()) rows.push(splitTableRow(lines[index++]));
      blocks.push(<div key={key++} className="my-2 overflow-x-auto"><table className="min-w-full border-collapse text-left text-xs"><thead><tr>{headers.map((cell, i) => <th key={i} className="border border-line bg-secondary px-2.5 py-1.5 font-semibold text-ink">{renderInline(cell, `th-${key}-${i}`)}</th>)}</tr></thead><tbody>{rows.map((row, ri) => <tr key={ri}>{headers.map((_, ci) => <td key={ci} className="border border-line px-2.5 py-1.5">{renderInline(row[ci] ?? "", `td-${key}-${ri}-${ci}`)}</td>)}</tr>)}</tbody></table></div>);
      continue;
    }

    const heading = line.match(/^(#{1,6})\s+(.+)$/);
    if (heading) {
      const level = heading[1].length;
      const Heading = [`h1`, `h2`, `h3`, `h4`, `h5`, `h6`][level - 1] as React.ElementType;
      blocks.push(<Heading key={key++} className="my-2 font-semibold text-ink">{renderInline(heading[2], `heading-${key}`)}</Heading>);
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
      blocks.push(<List key={key++} className={`my-2 space-y-1 pl-5 ${ordered ? "list-decimal" : "list-disc"}`}>{items.map((item, i) => <li key={i}>{renderInline(item, `list-${key}-${i}`)}</li>)}</List>);
      continue;
    }

    if (line.startsWith("> ")) {
      const quote: string[] = [];
      while (index < lines.length && lines[index].startsWith("> ")) quote.push(lines[index++].slice(2));
      blocks.push(<blockquote key={key++} className="my-2 border-l-2 border-accent pl-3 text-muted">{quote.map((part, i) => <div key={i}>{renderInline(part, `quote-${key}-${i}`)}</div>)}</blockquote>);
      continue;
    }

    const paragraph: string[] = [];
    while (index < lines.length && lines[index].trim() && !/^(#{1,6}\s|```|> )/.test(lines[index]) && !/^\s*([-*+] |\d+\. )/.test(lines[index])) paragraph.push(lines[index++]);
    blocks.push(<p key={key++} className="my-1 whitespace-pre-wrap">{renderInline(paragraph.join("\n"), `paragraph-${key}`)}</p>);
  }

  return <div className="break-words">{blocks}</div>;
}
