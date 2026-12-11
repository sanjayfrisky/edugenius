# SKILLS.md — EduGenius AI Agent Skills

This document defines the technical skills and workflows AI agents should follow when developing EduGenius AI.

## Skill 1: Python Backend Development

Responsibilities:

- Develop FastAPI endpoints.
- Implement reusable Python functions.
- Use proper type hints.
- Validate request and response data.
- Handle exceptions.
- Follow clean code principles.

Requirements:

- Keep functions approximately 30–60 lines where practical.
- Separate routes, services, schemas and business logic.
- Write unit tests.

## Skill 2: Frontend Development

Responsibilities:

- Develop Next.js components.
- Build responsive interfaces.
- Connect frontend APIs to FastAPI.
- Implement authentication flows.
- Display loading, success and error states.

Requirements:

- Reuse components.
- Keep frontend and backend responsibilities separate.
- Never expose backend API secrets.
- Preserve existing UI functionality.

## Skill 3: PDF Processing and Data Ingestion

Responsibilities:

- Accept PDF uploads.
- Validate PDF files.
- Extract text.
- Clean extracted content.
- Track document processing status.

Requirements:

- Handle empty and corrupted PDFs.
- Handle extraction errors.
- Record ingestion progress.
- Avoid duplicate processing.

## Skill 4: Text Chunking

Responsibilities:

- Divide extracted documents into meaningful chunks.
- Configure chunk size and overlap.
- Preserve document and page metadata.
- Prepare chunks for embedding generation.

Requirements:

- Avoid losing important context.
- Maintain chunk ordering.
- Associate chunks with their source document.

## Skill 5: Embedding Generation

Responsibilities:

- Generate vector embeddings.
- Process embeddings in batches.
- Handle provider errors.
- Validate embedding dimensions.

Requirements:

- Use the configured embedding model.
- Maintain consistent vector dimensions.
- Retry temporary failures safely.
- Never mark failed embeddings as successful.

## Skill 6: Supabase and Vector Database

Responsibilities:

- Connect FastAPI to Supabase.
- Store document metadata.
- Store chunks and embeddings.
- Implement vector similarity search.
- Enforce document ownership and access control.

Requirements:

- Review existing database schemas before changes.
- Use secure authentication and authorization.
- Respect Row Level Security.
- Avoid exposing service-role credentials.
- Verify successful database writes.

## Skill 7: RAG Pipeline Development

Responsibilities:

- Retrieve relevant document chunks.
- Construct context for AI models.
- Generate grounded answers.
- Preserve source references.

Requirements:

- Retrieve relevant chunks only.
- Avoid unsupported answers.
- Handle empty retrieval results.
- Include source information where available.
- Evaluate retrieval quality.

## Skill 8: AI Agent Development

Required agent responsibilities:

### Summary Agent

- Generate structured summary notes.
- Identify important concepts.
- Adjust complexity based on difficulty.

### MCQ Agent

- Generate 20 MCQs.
- Provide correct answers.
- Provide explanations.

### Short Answer Agent

- Generate 5 short-answer questions.
- Provide model answers.

### Study Pack Coordinator

- Coordinate the individual agents.
- Validate generated outputs.
- Assemble the complete study pack.

Requirements:

- Give each agent a clear responsibility.
- Handle agent failures.
- Validate structured outputs.
- Avoid unnecessary duplicate model calls.

## Skill 9: LangSmith Observability

Responsibilities:

- Trace agent executions.
- Monitor model calls.
- Trace ingestion and retrieval.
- Identify failures and latency.
- Inspect execution history.

Requirements:

- Use the EduGenius-AI LangSmith project.
- Add useful trace names.
- Avoid logging sensitive information.
- Monitor errors and performance.

## Skill 10: Testing and Quality Assurance

Responsibilities:

- Write unit tests.
- Write integration tests.
- Test API endpoints.
- Test authentication.
- Test ingestion and RAG.
- Test export functionality.

Requirements:

- Test successful scenarios.
- Test invalid inputs.
- Test error handling.
- Test fallback behavior.
- Report actual test results.

## Skill 11: Git and Documentation

Responsibilities:

- Maintain meaningful commit history.
- Write descriptive commit messages.
- Update project documentation.
- Maintain `.env.example`.
- Keep `.gitignore` secure.

Requirements:

- Never commit real `.env` files.
- Never commit API keys.
- Do not rewrite existing Git history without permission.

## Skill 12: Debugging and Error Recovery

Responsibilities:

- Reproduce errors.
- Identify root causes.
- Inspect logs and stack traces.
- Implement targeted fixes.
- Add regression tests.

Requirements:

- Do not hide errors.
- Do not apply random fixes.
- Do not remove working functionality.
- Verify fixes before reporting completion.

## General Skill Execution Rule

Every agent must:

1. Read `AGENTS.md` before working.
2. Identify the relevant skill in this document.
3. Inspect existing implementation.
4. Follow the project rules.
5. Implement one logical task at a time.
6. Test the changes.
7. Report the results.

Do not claim that a skill or feature is implemented unless it has actually been verified.
