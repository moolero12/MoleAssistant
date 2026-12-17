# Tasks

- [x] T001 Start a private Langfuse instance and verify project ingestion.
- [x] T002 Preserve opt-in local metrics and correlate desktop and FastAPI turns.
- [x] T003 Add allowlisted provider observations and validate real exports.
- [x] T004 Run regression checks and document access.

The Observations API returned an authenticated Windows trace containing the
desktop turn, FastAPI request, OpenClaw attempt and direct Groq fallback.
Parent IDs matched and no spans contained input or output. The Groq
observation included numeric usage from the provider. This test used the
text diagnostic launcher. Capture, transcription and wake are exercised
by offline tests.
