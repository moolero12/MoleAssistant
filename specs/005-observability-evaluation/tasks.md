# Observability and evaluation tasks

- [x] T001 Implement sanitized local metrics and optional Langfuse export.
- [x] T002 Wire voice and command phase instrumentation.
- [x] T003 Add the Spanish dataset and safe evaluation commands.
- [x] T004 Run privacy, failure, integration and baseline checks and open a PR.

## Observed local baseline

- The text suite evaluated 35 scenarios and 120 steps across three passes.
  Intent and outcome accuracy were 100%, with zero unintended effects.
  Three of 42 simulated tool attempts were deliberate device failures.
  Step latency was 1.10 ms p50 and 1.58 ms p95 on this Windows machine.
- The acoustic smoke test used two prerecorded replies, one cropped command,
  and one second of synthetic silence, repeated three times per model.
  Both models matched all intent labels and produced 3 word edits over 30
  reference words. Measured transcription p50/p95 were 381/418 ms for base
  and 1138/1249 ms for small. Model loading is excluded from those timings.
  This small synthetic sample is not a benchmark of live voices or rooms.
- A real console turn wrote only allowlisted phase data to local JSONL.
  Langfuse SDK 5.3.0 produced an allowlisted span in an in-memory exporter.
  Live account connectivity, wake-word false activations and LLM costs were
  not measured.
- The complete dependency audit found no known vulnerabilities.
