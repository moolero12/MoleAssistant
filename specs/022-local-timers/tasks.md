# Local timer implementation

- [x] Add validated timer commands and thread-safe, session-local countdowns.
- [x] Add the active tasks panel and use the audio handoff for expiry.
- [x] Generate and validate the updated Pocket TTS bank.
- [x] Verify and record timer flows in the desktop.

The Windows test used simulated transcripts and real speaker output. It
started two timers, observed changing countdowns, cancelled one through its
row button and played the other timer's local alert once. The Pocket TTS
bank validated all 248 WAV files after installation.
