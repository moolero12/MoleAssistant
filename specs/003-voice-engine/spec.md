# Voice engine

On Windows 11, open a local window and hold the talk button or Space. Release
to close the microphone and transcribe Spanish. Each capture is bounded to
15 seconds. Losing window focus or closing the window cancels an active
capture. Silence and failure have visible outcomes. A new capture cannot
start while a session is processing.

- List input and output devices with IDs and check the selected formats.
- Use local multilingual Faster Whisper in CPU INT8 with Silero VAD. Support
  base and small, with base as the starting model. Provisioning is explicit.
  Recognition runs with no credentials or network-backed provider.
- Transcribe a local WAV for repeatable diagnostics. Play a local project cue
  or a prerecorded reply by ID. An optional post-capture cue uses the selected
  output and plays after the mic is closed.
- Keep captured PCM and recognized text in memory. Display text to the local
  user. Keep models and recorded evaluation data out of Git.
- Verify half-duplex behavior, cancellation, missing devices or models,
  silent input, and fixture transcription. Record physical verification separately.

Wake-word activation and command orchestration belong to later milestones.
