# EduGenius.AI

EduGenius.AI is an AI study assistant that turns course PDFs and lecture material into searchable study resources. Students can upload documents, ask questions grounded in their own material, and generate study packs with summaries, multiple-choice questions, short-answer questions, a glossary, and a suggested study order. The app also supports streaming answers, document ingestion and retrieval, authentication, and study-material exports.

## What the project does

- Accepts PDF study materials and extracts, cleans, chunks, and indexes their text.
- Stores document chunks and 768-dimensional Gemini embeddings in Supabase PostgreSQL with `pgvector` for semantic retrieval.
- Answers questions using retrieved chunks and returns source citations where available.
- Generates study packs through LangGraph agents for summaries, MCQs, and short-answer questions.
- Provides authenticated document storage and user-scoped data access through Supabase Auth, Storage, and row-level security.
- Supports streamed responses and fallback between configured AI providers.

## Technology and AI models

- **Frontend:** Next.js App Router, React, TypeScript, Tailwind CSS.
- **API:** FastAPI and Python.
- **Data and authentication:** Supabase Auth, PostgreSQL, `pgvector`, and Supabase Storage.
- **AI orchestration:** LangGraph study-pack workflow, with LangSmith tracing available as an option.
- **Text generation providers:** Gemini, Groq, and OpenRouter are the standard provider order. Mistral is also implemented as an optional provider and can be added to `AI_PROVIDER_ORDER`.
- **Embeddings:** Google Gemini `gemini-embedding-001`, configured for 768 dimensions.

The application can try more than one generation provider so a temporary provider outage or quota limit does not have to stop a request. Provider choice also lets deployments use the model and account that fit their latency, quality, and quota needs. The default text models are `gemini-3.8-flash`, `openai/gpt-oss-120b`, `nvidia/nemotron-3-super-120b-a12b:free`, and `mistral-small-latest` for Gemini, Groq, OpenRouter, and Mistral respectively. Model availability and provider account access depend on each provider.

## Run locally

### Requirements

- Python 3.10 or later.
- Node.js and npm compatible with the Next.js version in `frontend/package.json`.
- A Supabase project with the required database schema, authentication, storage bucket, and policies configured.
- At least one supported text-generation provider key. PDF embedding and semantic retrieval require a Gemini API key.

### 1. Configure environment variables

Create a root `.env` for backend settings and `frontend/.env.local` for frontend settings. Use the environment-variable table below to choose values. Keep both files local and do not commit them.

### 2. Configure Supabase

Apply the project’s reviewed SQL migrations in the required order, then configure Supabase Auth providers and the private `study-materials` storage bucket with owner-scoped policies. Confirm that the database schema and RLS policies required by the app are installed before trying document upload or chat.

### 3. Install backend dependencies and start FastAPI

From the project root in PowerShell:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.main:app --reload --port 8000
```

The API will be available at `http://127.0.0.1:8000`.

### 4. Install frontend dependencies and start Next.js

In a second PowerShell terminal, from the project root:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`. Sign in through the configured Supabase Auth provider.

## Environment variables

The backend loads values from the project-root `.env` and `frontend/.env.local`. The frontend only reads variables prefixed with `NEXT_PUBLIC_`; those values are visible in the browser bundle. Only use public/publishable Supabase keys there. Never put provider keys or Supabase service-role keys in frontend variables.

| Variable | Required? | Purpose |
| --- | --- | --- |
| `SUPABASE_URL` | Yes, backend | Supabase project URL for backend Auth, database, and Storage requests. |
| `SUPABASE_PUBLISHABLE_KEY` | Yes, backend | Public/publishable key used by the backend Supabase client; requests use the authenticated user’s verified JWT and RLS. `SUPABASE_ANON_KEY` and legacy key aliases are accepted by the loader. |
| `NEXT_PUBLIC_SUPABASE_URL` | Yes, frontend | Supabase URL used by browser and server-side frontend authentication clients. |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Yes, frontend | Public/publishable Supabase key used by the frontend. This is public by design; do not use a service-role key. |
| `NEXT_PUBLIC_API_URL` | Optional | Backend API base URL for the frontend. Defaults to `http://127.0.0.1:8000` locally. |
| `GEMINI_API_KEY` | Required for Gemini generation and embeddings | Authenticates Gemini text generation and the Gemini embedding model used by document retrieval. |
| `GROQ_API_KEY` | Optional provider | Enables Groq as a generation provider and fallback. |
| `OPENROUTER_API_KEY` | Optional provider | Enables OpenRouter as a generation provider and fallback. |
| `MISTRAL_API_KEY` | Optional provider | Enables the implemented Mistral generation provider. Add `Mistral` to `AI_PROVIDER_ORDER` to select it. |
| `AI_PROVIDER_ORDER` | Optional | Comma-separated text-generation preference, for example `Gemini,Groq,OpenRouter`. Configured providers are attempted in this order; standard providers can still be appended as fallback. |
| `GEMINI_MODEL` | Optional | Overrides the default Gemini text-generation model. |
| `GROQ_MODEL` | Optional | Overrides the default Groq text-generation model. |
| `OPENROUTER_MODEL` | Optional | Overrides the default OpenRouter text-generation model. |
| `MISTRAL_MODEL` | Optional | Overrides the default Mistral text-generation model. |
| `OPENROUTER_BASE_URL` | Optional | Overrides the OpenRouter-compatible API base URL. |
| `CORS_ORIGINS` | Optional | Comma-separated extra frontend origins allowed by the backend; local Next.js origins are included by default. |
| `SUPABASE_JWT_AUDIENCE` | Optional | JWT audience expected by backend authentication; defaults to `authenticated`. |
| `LANGSMITH_TRACING` | Optional | Enables LangSmith tracing when set to `true` and an API key is configured. Defaults to disabled. |
| `LANGSMITH_API_KEY` | Optional | Authenticates the backend with LangSmith when tracing is enabled. Keep it server-side. |
| `LANGSMITH_PROJECT` | Optional | LangSmith project name for traces; defaults to `edugenius-ai`. |

Additional tuning variables are optional. Examples include `AI_PROVIDER_MAX_CONCURRENCY`, `AI_PROVIDER_MAX_ATTEMPTS`, provider-specific queue and HTTP timeout settings, `GROQ_TPM_BUDGET`, `AI_REQUEST_DEADLINE_SECONDS`, `SUMMARY_CHUNK_TOKEN_BUDGET`, and `EMBEDDING_MAX_CONCURRENCY`. They tune throughput, retries, request duration, chunk sizing, and parallel embedding work; defaults are provided in the code.

## Tests and checks

Backend tests (mocked where external services would otherwise be needed):

```powershell
.venv\Scripts\python.exe -m pytest backend/tests/ -v
```

Frontend lint, TypeScript check, and production build:

```powershell
cd frontend
npm run lint
npx tsc --noEmit
npm run build
```
