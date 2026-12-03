# Observability and evaluation plan

Keep metrics context independent of the command graph and the voice session.
Use monotonic timing for phases and precise outcomes. Record one allowlisted
object per turn in an optional local JSONL file. An explicitly enabled
Langfuse exporter uses a separate OpenTelemetry tracer provider and the
same safe projection. No generic LangChain callback sees raw graph state.

Build a reproducible UTF-8 dataset and evaluate the actual parser and
orchestrator with a simulated desktop. Add separate offline WAV evaluation
against an explicit machine-local manifest with transcript and expected
intent. Measure elapsed time and process CPU time, and report the limits of
synthetic and prerecorded samples.

Base work on staging. Integrate graph phases and the evaluation runner with
the command milestone after its PR is merged. Test the sink failure paths
without an external account or service.
