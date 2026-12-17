# Tasks — Offline Audio Assets

## Setup and foundations

- [x] T001 Verify the Windows Python 3.12.16 environment and lockfile.
- [x] T002 Provision separate voice and cue directories covered by Git ignore rules.

## User Story 1 — Plan and generate a speech pack

- [x] T003 [US1] Validate all 240 entries in `voice-downloader/catalog.es-ES.json` against FR-001 and SC-001.
- [x] T004 [US1] Exercise planning, sample confirmation and spending limits in `voice-downloader/test_download.py` against FR-002 and FR-006.
- [x] T005 [US1] Test file reuse, WAV validation and uncertain request recovery in `voice-downloader/test_download.py` against FR-003, FR-004 and SC-002.

## User Story 2 — Generate and identify interface cues

- [x] T006 [US2] Retain the cue downloader and eight prompts in `voice-downloader/download_sfx.py` against FR-002 and FR-003.
- [x] T007 [US2] Verify the regression for stereo WAV responses, allowance checks and interruption recovery in `voice-downloader/test_download_sfx.py` against FR-002, FR-003, FR-004 and FR-006.

## User Story 3 — Validate and provision offline assets

- [x] T008 [US3] Document local provisioning in `assets/audio/README.md` and `voice-downloader/README.md` against FR-005.
- [x] T009 [US3] Verify both actual banks and record results against SC-003 in `specs/001-audio-assets/verification.md`.
- [x] T010 [US3] Verify there is no generated media or private manifest in the publication diff against SC-004.
