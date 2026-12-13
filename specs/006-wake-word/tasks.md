# Wake phrase tasks

- [x] T001 Pin the Vosk model and implement offline detection and WAV evaluation.
- [x] T002 Integrate the foreground wake lifecycle with manual capture.
- [x] T003 Verify positive and negative samples and the audio lifecycle.
- [x] T004 Record limits and open a PR toward staging.

## Verification

- The Vosk 0.3.45 runtime loaded the pinned Vosk small Spanish 0.42 model.
  Clean installation passed archive hashing, extraction and idempotence.
- The streaming detector accepted all eight synthetic positive samples and
  rejected all thirteen negatives, including similar phrases, a combined
  wake phrase and command, and silence. The positives used two speakers of
  the [Piper Spanish sharvard voice](https://huggingface.co/rhasspy/piper-voices/raw/main/es/es_ES/sharvard/medium/MODEL_CARD),
  two input rates and some low-level synthetic noise.
- It rejected all 240 existing Spanish response WAVs, representing 485
  seconds of additional negative audio. These prerecorded clips and short
  synthetic samples do not establish a real-world false activation rate.
- A real Tk window with simulated audio verified explicit arming, stopping
  the listener before automatic capture, prompt ordering, push-to-talk
  priority, rearming after reply playback, and disarming on focus loss.
- Live acoustic validation with the owner's voice and representative rooms
  remains pending. The dependency audit found no known vulnerabilities.
- After integrating the VPS notes feature, a Tk smoke test with simulated audio
  and responses exercised automatic and manual capture in the same window,
  showing OpenClaw and direct Groq results with their sources. The client
  kept wake listening suspended while the summary request was in progress.
