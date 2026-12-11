# AGENTS.md — EduGenius AI Project Rules

## 1. Project Overview

Project: EduGenius AI – AI Study Guide Generator.

Purpose:
Allow students to upload lecture PDFs and generate:
- Summary notes
- 20 MCQs with answers and explanations
- 5 short-answer questions with model answers
- Key terms glossary
- Suggested study order
- PDF and CSV exports

Technology stack:
- Frontend: Next.js
- Backend: FastAPI
- Database: Supabase PostgreSQL
- Authentication: Supabase Auth
- File storage: Supabase Storage
- AI providers: Gemini, Groq and Mistral
- AI orchestration: LangChain / LangGraph where implemented
- Monitoring: LangSmith
- RAG: Document ingestion, chunking, embeddings and vector retrieval

## 2. Mandatory Development Rules

Every AI agent working on this project MUST follow these rules.

### Rule 1: Function Length
- Keep functions approximately 30–60 lines where practical.
- Each function should have one clear responsibility.
- Split large functions into smaller reusable functions.
- Avoid unnecessary code duplication.

### Rule 2: Error Handling
- Implement proper error handling in every important operation.
- Use try/except blocks where appropriate.
- Never silently ignore errors.
- Return meaningful error messages.
- Log errors with enough context to debug them.
- Handle unexpected errors using a safe fallback response.
- Do not expose API keys, passwords or internal secrets in error messages.

### Rule 3: Fallback Handling
- Implement fallback handling for unexpected or unavailable services.
- Handle AI provider failures gracefully.
- Handle database connection failures.
- Handle invalid PDFs and extraction failures.
- Handle embedding and vector-storage failures.
- Do not report success when an operation has failed.

### Rule 4: Git Commit History
- Maintain meaningful Git commit history throughout development.
- Commit completed features and logical changes separately.
- Use descriptive commit messages.
- Do not make one giant commit containing unrelated changes.
- Do not rewrite or delete existing commit history without permission.
- Never commit secrets or sensitive data.

Suggested commit messages:
- feat: implement PDF ingestion
- feat: add document chunking
- feat: integrate embeddings
- feat: implement semantic retrieval
- fix: improve ingestion error handling
- test: add RAG pipeline test cases
- docs: update project documentation

### Rule 5: Test Cases and Logic
- Create test cases for important functions.
- Test successful execution.
- Test invalid inputs.
- Test failure scenarios.
- Test fallback behavior.
- Test API endpoints.
- Test authentication and authorization.
- Test PDF ingestion, chunking, embeddings and retrieval.
- Never claim a feature is working without testing it.

### Rule 6: Problem Statement
Maintain a clear problem statement in the project documentation.

Explain:
- What problem students face.
- Why the problem matters.
- How EduGenius AI solves it.
- What makes the application useful.
- Project objectives and expected outcomes.

Do not change the original project objectives without permission.

### Rule 7: Environment Variables and Secrets
- Never commit `.env`, `.env.local` or files containing real secrets.
- Add sensitive environment files to `.gitignore`.
- Commit `.env.example` containing placeholder values only.
- Never print API keys in logs.
- Keep backend secrets on the backend.
- Never expose private service-role keys to the frontend.

## 3. Project Preservation Rules

- Inspect existing code before making changes.
- Do not recreate working modules unnecessarily.
- Do not remove existing features.
- Preserve existing API endpoints and response formats unless explicitly approved.
- Do not change database schemas without reviewing existing schemas first.
- Do not replace existing AI providers without permission.
- Avoid hardcoded credentials.
- Avoid mock implementations presented as completed features.

## 4. RAG Development Rules

Follow this pipeline:

1. PDF upload
2. Text extraction
3. Text cleaning
4. Text chunking
5. Embedding generation
6. Batch processing
7. Supabase vector storage
8. Semantic retrieval
9. Context construction
10. AI response generation

Requirements:
- Track ingestion status.
- Support batch processing.
- Handle retries safely.
- Prevent duplicate chunk insertion.
- Record useful ingestion errors.
- Verify embeddings before marking ingestion successful.
- Preserve document ownership and access restrictions.

## 5. LangSmith Monitoring Rules

- Trace important AI operations.
- Trace document ingestion and retrieval.
- Trace AI agent execution.
- Track execution time and errors.
- Do not expose secrets or unnecessary personal student data in traces.

## 6. Agent Working Procedure

Before implementation:
1. Inspect the project structure.
2. Understand existing implementation.
3. Identify dependencies.
4. Explain the planned changes.

During implementation:
1. Work phase by phase.
2. Modify only relevant files.
3. Follow the mandatory rules.
4. Add appropriate tests.
5. Preserve existing functionality.

After implementation:
1. Run relevant tests.
2. Report modified files.
3. Report test results.
4. Explain remaining issues.
5. Wait for user approval before starting the next phase.

## 7. Final Principle

Code quality, security, maintainability, testing and project stability are more important than implementing features quickly.
