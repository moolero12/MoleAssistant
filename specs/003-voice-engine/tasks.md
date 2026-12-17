# Voice engine tasks

- [x] T001 Lock optional audio dependencies and implement device and model adapters.
- [x] T002 Implement hold-to-talk, local playback, and diagnostics.
- [x] T003 Test session ordering, failures, and physical-device boundaries.
- [x] T004 Record validation and open a PR toward staging.

## Windows validation

- Ruff and Mypy passed. Pytest passed 44 tests and five subtests with 84.56%
  coverage of the audio tools and device-independent voice coordination.
- The default input reported 44.1 kHz mono. The default output accepted the
  24 kHz mono `listen_end` cue. Audibility and a live spoken turn require
  confirmation on the physical setup.
- A real Tk window with simulated press/release and fake capture completed
  capture, release, cue, and transcription in order.
- Faster Whisper 1.2.1 using PyAV 18.1.1 transcribed two prerecorded Spanish
  clips with `HF_HUB_OFFLINE=1`. Both models recognized the words in both clips
  and produced an empty transcript for one second of silence. Fresh-process
  runs took 1.4–1.7 seconds for base and 2.6–2.9 seconds for small on this PC.
  The fixtures use one synthetic voice and are not an accuracy benchmark.
- The lockfile audit found no known vulnerabilities.

## PyAV 19 compatibility

- The Windows adapter converts WAV files and in-memory captures to 16 kHz
  mono float32 before passing samples to Faster Whisper 1.2.1.
- With PyAV 19.0.2, both local models transcribed the same Spanish clip from
  disk and memory and returned an empty transcript for silence. Automated
  tests cover 44.1 kHz stereo resampling and invalid WAV input.
