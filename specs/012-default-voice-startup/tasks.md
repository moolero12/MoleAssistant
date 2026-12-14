# Tasks

- [x] T001 Enable one-command launch, missing model setup and offline fallback.
- [x] T002 Arm wake detection on window open and preserve pause and push-to-talk.
- [x] T003 Update startup documentation and verify the feature.

PowerShell simulations covered root startup, unavailable SSH, a failed
tunnel, manual and text diagnostics, and explicit remote diagnostic failure.
Python tests covered missing model preparation, manual fallback, background
wake, rearming, pause, and shutdown. Ruff, Mypy, the Python lock check and
135 tests passed.

The installed Vosk model detected eight of eight positive WAVs and rejected
all thirteen negative WAVs. The physical microphone check on Windows remains
separate from these tests.
