# One-command desktop startup and default wake listening

- **FR-001** Start the normal Windows session with `./mole.ps1` and no
  arguments. Enable local commands, the wake listener, and the existing VPS
  and Langfuse integrations when reachable. Keep diagnostic flags available
  on the existing launcher.
- **FR-002** Prepare missing pinned speech models on first startup. Keep
  prepared sessions usable offline. If the wake model or detector fails,
  retain push-to-talk when the transcription model is available.
- **FR-003** Treat intentionally opening the window as activation. Arm the
  local wake listener automatically and keep it available when another
  window has focus. Indicate the microphone state and offer pause and resume.
- **FR-004** Keep capture half-duplex. Pause the detector throughout command
  capture, processing and reply playback. Pause stops the wake listener and
  automatic capture. Cancel abandoned manual capture and stop all capture on
  window close. Keep standby audio local and ephemeral.
- **FR-005** If the VPS is unreachable, run local commands and keep local
  metrics. The explicit remote diagnostic still reports the remote failure.

Verify default startup, focus changes, pause, rearming, and shutdown using
fake audio. A live microphone rehearsal is recorded separately before merge.
