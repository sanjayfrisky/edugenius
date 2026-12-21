import assert from "node:assert/strict";
import test from "node:test";
import {
  deduplicateSources,
  extractSourcesSection,
  formatSourcesSection,
  tokenizeInlineCitations,
} from "./citations.ts";

const sources = [
  { source_id: "S1", document_name: "biology.pdf", page_number: 3 },
  { source_id: "S2", document_name: "biology.pdf", page_number: 8 },
];

test("tokenizes a single inline citation", () => {
  const parts = tokenizeInlineCitations("Evidence [S1] supports this.", sources);
  assert.deepEqual(parts.map((part) => part.type), ["text", "citation", "text"]);
  assert.equal(parts[1].type === "citation" && parts[1].source.document_name, "biology.pdf");
});

test("supports adjacent and repeated citations", () => {
  const parts = tokenizeInlineCitations("[S1][S2] then [S1]", sources);
  assert.deepEqual(
    parts.filter((part) => part.type === "citation").map((part) => part.source.source_id),
    ["S1", "S2", "S1"]
  );
});

test("leaves missing source references as readable text", () => {
  const parts = tokenizeInlineCitations("Missing [S9] source", sources);
  assert.equal(parts.map((part) => part.type === "text" ? part.value : "").join(""), "Missing [S9] source");
  assert.equal(parts.some((part) => part.type === "citation"), false);
});

test("deduplicates source entries by source ID", () => {
  const unique = deduplicateSources([sources[0], { ...sources[0], document_name: "duplicate.pdf" }]);
  assert.equal(unique.length, 1);
  assert.equal(unique[0].document_name, "biology.pdf");
});

test("formats one deduplicated bottom Sources section", () => {
  assert.equal(
    formatSourcesSection([sources[0], sources[0]]),
    "Sources:\n[S1] biology.pdf — page 3"
  );
});

test("recovers legacy source metadata from the saved Sources section", () => {
  const parsed = extractSourcesSection("Answer cites [S1][S2].\n\nSources:\n[S1] biology.pdf — page 3\n[S2] notes.pdf");
  assert.equal(parsed.body, "Answer cites [S1][S2].");
  assert.deepEqual(parsed.sources, [
    { source_id: "S1", document_name: "biology.pdf", page_number: 3 },
    { source_id: "S2", document_name: "notes.pdf", page_number: null },
  ]);
});
