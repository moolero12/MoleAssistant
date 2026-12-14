# End-to-end observability in Langfuse

- **FR-001** Provide a private self-hosted dashboard with a project dedicated
  to M.O.L.E. Access is through SSH. Keep local-only metrics available.
- **FR-002** When Langfuse export is enabled, correlate the desktop turn,
  FastAPI request and provider attempts with one trace ID. Record the observed
  phases, timings, status and token counts reported by the provider.
- **FR-003** Export only allowlisted technical fields. Keep audio,
  transcripts, summaries, notes, API tokens and provider errors out of Langfuse.
- **FR-004** A telemetry failure must leave local commands and the existing
  notes and fallback paths usable. Ordinary sessions remain opt-in for export.

Acceptance requires a trace read back from Langfuse, evidence that the notes
providers keep working and local regression tests that avoid calls to paid
services. Acoustic testing is separate.
