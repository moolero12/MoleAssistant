# Feature Specification — Offline Audio Assets

- **Feature branch** `feature/001-audio-assets`
- **Created** 2026-12-03
- **Status** Draft for review

M.O.L.E. needs a prerecorded speech bank and short interface cues that can be
provisioned before the assistant runtime comes online. The project already
has local audio. This change brings the standalone tools and the reproducible
asset contract into version control.

## User Scenarios & Testing

### User Story 1 — Plan and generate a speech pack (P1)

A developer can inspect the 240 Castilian Spanish responses and see the
pending requests and estimated credits before providing a key or generating
audio. An approved run uses the configured voice and Eleven v4 to produce
usable audio.

1. Given the versioned catalog, running the CLI without execution options
   reports the pending clips and cost estimate without network traffic.
2. Given an authorized run, the CLI checks the provider allowance, writes a
   sample first, and waits for approval before generating the remaining clips.
3. Given previously completed clips, a rerun reuses matching, verified files.

### User Story 2 — Generate and identify interface cues (P2)

A developer can provision separate cues for listening, capture completion,
confirmation, error, cancellation, mic mute, mic unmute and standby.

1. Given a valid account with sufficient included credits, the cue CLI requests
   eight named effects using ElevenLabs Sound Effects v3.
2. Given a valid WAV response with a different supported PCM format, the tool
   publishes a verified mono 24 kHz WAV and records its generation metadata.
3. Given an uncertain provider response, playback assets already saved are
   preserved and the next invocation stops before submitting a duplicate.

### User Story 3 — Validate and provision offline assets (P1)

A maintainer can copy each bank with its manifest and check that all expected
clips are present, match their checksums, and are playable without a provider
connection or API key.

1. Given both intact banks, local validation reports 240/240 voice clips and
   8/8 cues.
2. Given a missing, truncated or changed clip, validation fails and identifies
   the bank or clip that requires attention.

## Requirements

- **FR-001** The UTF-8 catalog MUST have stable IDs, Spanish text, categories,
  and 60 essential, 120 extended and 60 future clips. Optional formal address
  variants MUST have their own IDs.
- **FR-002** The CLI MUST make offline simulation its default. Billable
  operations require explicit authorization. Speech execution checks the
  provider account, enforces an approved credit limit, and pauses for sample
  approval. The cue tool checks included credits and preserves enough allowance
  for its upper estimate on a Pay As You Go account.
- **FR-003** Store validated 16-bit mono PCM WAVs at 24 kHz in separate voice
  and cue banks under `assets/audio/`. Their manifests MUST identify clips,
  generation settings and file integrity. Cues also record the provider's
  subscription tier and status when available.
- **FR-004** Publish audio and manifest updates atomically. An uncertain
  generation MUST stop continuation until the previous result is reconciled.
  Verified matching WAVs MUST be reused.
- **FR-005** Credentials, generated WAVs and private manifests MUST remain
  outside version control. Usage rights follow the plan and terms at generation.
- **FR-006** Catalog planning, validation, quota decisions, and recovery MUST
  be verifiable with local files and simulated provider responses.

### Key Entities

- **Catalog clip** — a stable text asset with a category, pack, and register.
- **Cue** — an audible marker for a defined assistant state transition.
- **Bank manifest** — the mapping from asset IDs to WAV paths, hashes and
  relevant generation details.

## Success Criteria

- **SC-001** The default simulation reads all 240 catalog entries offline.
- **SC-002** Complete test batches produce valid files, and a second run with
  the same bank sends zero generation requests.
- **SC-003** The two actual local banks validate on Windows with Python 3.12.16.
- **SC-004** The staged changes contain the tools, catalog, and documentation,
  and the generated media and manifests are covered by Git ignore rules.

## Assumptions

The project owner supplies the API key and voice ID at execution time. The
bank is provisioned locally. Voice capture, runtime playback coordination,
permissioned Windows actions and CI belong to later milestones.
