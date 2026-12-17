# Observability and evaluation

Measure local voice and command turns without retaining recordings or
transcripts. Both metrics output and remote export are opt-in. The assistant
continues if a sink is unavailable.

- Use random session and turn IDs. Measure capture, transcription, intent
  resolution, validation, authorization, execution, reply selection and
  playback. Record bounded outcomes, phase timings and the local model.
- Offer UTF-8 JSON Lines locally and optional Langfuse SDK export. Export only
  the typed projection. Never send text, arguments, exceptions, paths, audio
  or credentials as trace payloads. Missing credentials use the local sink.
- Provide a versioned Spanish command dataset and reproducible evaluation
  with simulated Windows effects. Include variants, unsupported and compound
  requests, simulated noise, invalid or denied commands, cancellation,
  device errors and missing bank audio.
- Provide optional evaluation of explicitly labelled local WAVs with real
  offline recognition. Distinguish text routing, simulated tool success and
  acoustic measurements. Wake-word false activations and LLM costs remain
  unmeasured until those features exist.

The initial text dataset must reach 95% intent and outcome accuracy and zero
unintended actions. Report observed p50 and p95 without setting an unmeasured
latency threshold.

## Acceptance criteria

- Given default settings, completing a command creates no metrics file and
  initializes no remote exporter. When local metrics are enabled, a completed
  turn produces one record without audio, input text or command arguments.
- Given missing credentials, a non-HTTPS endpoint, or an exporter failure,
  the turn still returns its response and the configured local sink remains
  available. Given conflicting environment labels, the exported trace uses
  only the application's fixed release and environment labels.
- Given labelled text or WAV cases, an unexpected effect, outcome, or
  acoustic intent mismatch is reflected in the report and returns a failing
  process status.
