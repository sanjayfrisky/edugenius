# EduGenius.AI — RAG-Based AI Study Assistant

EduGenius.AI is an AI-powered study assistant built with **Next.js (App Router, TypeScript, Tailwind CSS)**, **FastAPI**, **Supabase (Auth, PostgreSQL + pgvector, Storage)**, and **LangGraph** with centralized **Gemini -> Groq -> OpenRouter** provider fallback.

## Architecture

- **Frontend (`frontend/`)**: Next.js 16, React 19, TypeScript, Tailwind CSS v4, `lucide-react`, `Inter`.
- **Backend (`backend/` & `modules/`)**: FastAPI, LangGraph study-pack supervisor (`summary_agent`, `mcq_agent`, `short_qa_agent`), deterministic PDF extraction/cleaning/chunking (`pypdf`), and RAG Q&A.
- **Embeddings & Vector Search**: Gemini `gemini-embedding-001` (`768` dimensions, batched & cached by content hash) stored in Supabase `pgvector` (`document_chunks`) with `match_document_chunks` (`SECURITY INVOKER` + `auth.uid()` RLS).
- **LLM Fallback Priority**:
  1. **Primary**: Google Gemini (`GEMINI_API_KEY`, `GEMINI_MODEL`)
  2. **Secondary**: Groq (`GROQ_API_KEY`, `GROQ_MODEL`)
  3. **Third Fallback**: OpenRouter (`OPENROUTER_API_KEY`, `OPENROUTER_MODEL`)

## Setup Instructions

### 1. Environment Variables

Copy `.env.example` to `.env` (backend) and `frontend/.env.local.example` to `frontend/.env.local` (frontend) and fill in your own keys:

- `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` (or `NEXT_PUBLIC_SUPABASE_URL` / `NEXT_PUBLIC_SUPABASE_ANON_KEY`)
- `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`
- `OPENROUTER_MODEL=nvidia/nemotron-3-super-120b-a12b:free` (or another active OpenRouter model)

Never commit `.env` or `.env.local` files.

### 2. Supabase Setup

1. Apply migrations in `supabase/migrations/` (`001_chat_conversations.sql`, `002_rag_vector_schema.sql`, `003_rag_match_chunks_rpc.sql`).
2. Ensure the private Storage bucket `study-materials` exists with owner-scoped RLS policies for authenticated users.
3. Enable Email/Password and Google OAuth in Supabase Auth if using Google sign-in.

### 3. Run Backend (FastAPI)

```powershell
.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --port 8000
```

### 4. Run Frontend (Next.js)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000/dashboard`.

## Testing

### Backend Unit & Reliability Tests (Mocked)

```powershell
.venv\Scripts\python.exe -m pytest backend/tests/ -v
```

### Frontend Lint, TypeScript & Production Build

```powershell
cd frontend
npm run lint
npx tsc --noEmit
npm run build
```
