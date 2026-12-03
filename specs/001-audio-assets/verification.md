# Convergence and Local Verification

Verified on Windows with Python 3.12.16 on 2026-12-03.

| Requirement | Evidence |
|---|---|
| FR-001 and SC-001 | Catalog test and offline dry run cover 240 unique entries across three packs. |
| FR-002 and FR-006 | Simulated speech and cue API tests exercise authorization, account checks, allowance limits and sample approval. |
| FR-003 and SC-003 | Voice validation returned 240/240 and cue validation returned 8/8. The cue regression verifies stereo to mono conversion and a 48 kHz to 24 kHz response. |
| FR-004 and SC-002 | Both tools have simulated reuse and recovery tests. An interrupted cue write is recovered from the saved API response without issuing a second POST. An uncertain failure is blocked. |
| FR-005 and SC-004 | Git ignore checks cover both WAV banks and private manifests. The publication paths include a variable placeholder for the voice ID and contain no provider credentials. |

```powershell
uv lock --check --offline
python -B -m unittest discover -s voice-downloader -v
python -B voice-downloader/download.py --pack all
python -B voice-downloader/download.py --validate --pack all
python -B voice-downloader/download_sfx.py --validate
```

The test suite passed all 22 tests. The Spec Kit prerequisite check located
the feature specification, plan, and tasks. No provider requests were
needed for this verification. Physical microphone and speaker integration
and GitHub Actions validation remain for their own milestones.
