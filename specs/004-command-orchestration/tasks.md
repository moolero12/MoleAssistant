# Command orchestration tasks

- [x] T001 Implement typed command routing, authorization, and session confirmation.
- [x] T002 Implement Windows effects and the console entry point.
- [x] T003 Integrate the command session into the voice window.
- [x] T004 Validate and publish a PR toward staging.

## Verification

- On this Windows machine, the allowlist found Calculator, Edge and VS Code.
  The default playback endpoint returned valid volume and mute values.
  Automated tests simulate system effects, including application launches.
- A local test drove a Tk window with simulated press and release events.
  Offline Faster Whisper recognized a prerecorded request containing
  «abre la calculadora». The command reached the fake Windows adapter and
  selected the real `apps.calculator_opened` bank clip for playback.
- The user confirmed live microphone capture and Spanish transcription in
  the preceding milestone. A live spoken command causing a Windows effect
  is a separate manual check.
- Auditing the lockfile with all extras returned no known vulnerabilities.
