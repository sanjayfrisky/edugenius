# EduGenius.AI — Complete Product Upgrade & Enterprise Frontend Implementation Plan

## 1. Current Architecture Summary

- **Frontend (`frontend/`)**: Next.js `16.5.1` (App Router), React `19.3.1`, TypeScript `^5`, Tailwind CSS `4.3.3` (`@theme inline` in `frontend/app/globals.css`), `lucide-react` icons, `Inter` font via `next/font/google`, and `ThemeProvider` (`edugenius_theme_v1` with `.dark` class).
- **Backend (`backend/` & `modules/`)**: FastAPI with Supabase JWT verification (`backend/core/security.py`), RLS-scoped Supabase PostgreSQL + Storage (`backend/db/client.py`, `backend/db/crud.py`), deterministic PDF extraction/cleaning/chunking (`modules/pdf_extractor.py`, `backend/ai/rag/text_cleaner.py`, `backend/ai/rag/chunking.py`), Gemini `gemini-embedding-001` (`768` dimensions, batched + cached in `backend/ai/rag/embeddings.py`), pgvector RPC `match_document_chunks` (`backend/ai/rag/retriever.py`, `backend/ai/rag/rag_chain.py`), and LangGraph study-pack orchestration (`backend/ai/agents/graph.py`) with fixed `Gemini -> Groq -> OpenRouter` fallback (`modules/ai_generator.py`).

---

## 2. Existing Functionality Inventory

### Already Working & Reusable
- **Authentication**: Supabase email/password + Google OAuth (`/login`, `/signup`, `/forgot-password`, `/reset-password`, `/auth/callback`).
- **PDF Upload & Indexing**: `POST /api/upload-pdf` -> private `study-materials` bucket -> `study_documents` & `ingestion_jobs` rows -> background `ingestion_dispatcher` -> `GET /api/ingestion/{job_id}` & `POST /api/ingestion/{job_id}/retry`.
- **RAG Q&A & Citations**: `POST /api/rag/ask` (streaming + non-streaming), owner-scoped `match_document_chunks`, `[S1]` inline citation tokens, `deduplicateSources`, `SourceDetails` chunk preview, and strict fallback message when no chunks match.
- **Conversation History**: Supabase `conversations` / `messages` persistence + localStorage fallback (`frontend/lib/chatStorage.ts`), search, date grouping (`Today`, `Yesterday`, `Previous 7 days`, `Older`), rename, delete, and new chat.
- **Study Pack & Quiz**: `POST /api/generate-study-pack` (20 MCQs, summary, 5 short Q&As, glossary, study order), `QuizView.tsx` (single/all-question modes, scoring, explanations, retry), and `POST /api/export/pdf` / `/csv` / `/txt`.

### Partially Implemented / Requiring Upgrade
- **Visual Design & Empty State**: `globals.css` currently uses `#DDE3E8` light / `#170612` dark; needs the dark aubergine + purple accent (`#D46AA6`) visual identity, subtle radial glow, faint perspective grid, glass-like cards, and the `LEARN` / `BEYOND.` (`INTELLIGENT STUDY PERFORMANCE`) empty state with 4 quick-action cards.
- **Toast Error Handling**: `ChatWindow.tsx` currently renders an inline alert box; needs a clean toast notification component for chat/API errors.
- **RAG Strict Out-of-Document Guardrail**: `rag_chain.py` returns `"I couldn't find relevant information..."` when `chunks` is empty, and `prompts.py` instructs the LLM to say so when excerpts lack the answer — should be aligned cleanly with `"I couldn't find this information in the selected document."` when no relevant chunks are retrieved.
- **Quiz Mode from Selected Document**: `QuizView.tsx` works on generated `StudyPack` MCQs, and `DashboardOverview.tsx` tracks `questionsPracticed`; needs seamless generation from a selected/indexed PDF document and real quiz attempt persistence (in-browser per-user storage) so Dashboard analytics reflect actual quiz scores, strong/weak topics, and study streak.
- **Dashboard Analytics**: `DashboardOverview.tsx` shows 3 basic cards; needs real-data study streak, quizzes taken, average score, documents indexed, strong/weak topics, recent quiz performance, and lightweight dark-aubergine SVG/CSS charts with honest empty states when no data exists.
- **Plugins Page**: `PluginsView.tsx` / `lib/plugins.ts` currently lists Google Drive, Notion, and Google Calendar; needs to display **Flashcards**, **Quiz Generator**, **Summarizer**, and **Glossary Generator** with real functional toggles where wired to existing study-pack/chat features and clear `Coming Soon` status where not yet implemented.
- **Settings Page**: `SettingsView.tsx` has profile, theme, notifications, and backend health; needs AI provider/model info (read-only from `/api/health`, no exposed keys), theme intensity option, actual conversation JSON/Markdown export, and confirmation-gated Clear Data.
- **Documentation & Sample PDF**: Root `README.md` is missing; `docs/IMPLEMENTATION_PLAN.md` is being created now; `cloud_computing_test_lecture_notes.pdf` needs to be checked/created for isolated dev/test verification.

---

## 3. New Components & Files Planned

- `docs/IMPLEMENTATION_PLAN.md` (this plan + checklist)
- `README.md` (root project setup, frontend/backend run, Supabase, AI providers, and test instructions)
- `frontend/components/ToastProvider.tsx` (or toast component for non-blocking error/success notifications)
- Lightweight chart/analytics helpers inside `frontend/components/DashboardOverview.tsx` (no heavy external charting dependency needed)

---

## 4. Potential Risks

1. **Contrast & Readability**: Using `#D46AA6` accent and `#170612` / `#240D20` surfaces must maintain WCAG AA contrast on buttons, badges, and text.
2. **Backend Contract Preservation**: Do not alter existing API routes, Supabase schemas, or `StudyPack` / `RAGResponse` shapes; persist quiz history/analytics per-user in `localStorage` rather than inventing unapproved DB migrations.
3. **Browser / Quota Limits**: Live E2E testing must minimize redundant AI calls and respect Gemini free-tier RPD limits (`20/day`) and OpenRouter model availability.

---

## 5. Testing Strategy

- **Backend**: `.venv\Scripts\python.exe -m pytest backend/tests/ -q` (existing 131+ mocked tests)
- **Frontend**: `cd frontend && npm run lint`, `npx tsc --noEmit`, `npm run build`
- **E2E & Browser**: Real local Next.js + FastAPI run with `cloud_computing_test_lecture_notes.pdf`, testing upload -> indexing -> RAG Q&A -> citations -> out-of-document guardrail -> difficulty -> quiz -> persistence, plus screenshots in `docs/screenshots/` if Chrome DevTools is available.

---

## 6. Phased Task Checklist

- [x] **Phase 1 — Audit and planning**: Inspect codebase and create `docs/IMPLEMENTATION_PLAN.md`.
- [x] **Phase 2 — Design system and frontend shell**: Dark aubergine + `#D46AA6` accent palette, radial glow, perspective grid, glass cards, TopNav, collapsible Sidebar.
- [x] **Phase 3 — Chat and document interface**: `LEARN / BEYOND.` empty state, 4 quick-action cards, toast errors, Markdown/code copy, deduplicated source chips, slim document toolbar + indexing stages.
- [x] **Phase 4 — RAG and indexing verification**: Verify document isolation, retrieval filtering, citation accuracy, out-of-document guardrail, and failed-job retry.
- [x] **Phase 5 — Quiz functionality**: Document-backed quiz generation, interactive answers, scoring, explanations, retry, and real attempt history.
- [x] **Phase 6 — Dashboard**: Real-data study streak, quizzes taken, average score, documents indexed, strong/weak topics, recent quiz/doc lists, and dark-aubergine charts with honest empty states.
- [x] **Phase 7 — Plugins and settings**: Flashcards, Quiz Generator, Summarizer, Glossary Generator plugins + Settings (profile, read-only provider info, theme & intensity, export chat, confirmed clear data) + `README.md`.
- [x] **Phase 8 — Testing and final polish**: Lint, TypeScript, backend tests, and production build passed (live browser E2E/screenshots pending Chrome remote debugging + authenticated test session).
