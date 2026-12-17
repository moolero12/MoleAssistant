# Implementation Plan — Offline Audio Assets

- **Branch** `feature/001-audio-assets`
- **Date** 2026-12-03
- **Specification** [spec.md](spec.md)

## Summary

Version the existing independent speech and cue tools. Keep their runtime
input as a versioned catalog and their output as local WAVs with manifests.
Document how to plan, authorize, provision, validate and recover an asset run.

## Technical Context

Python 3.12.16 on Windows x64, with the Python standard library. The provider
boundary is a small ElevenLabs HTTPS client reused by both tools. Tests use
unittest, simulated account responses and in-memory WAV fixtures. The runtime
contract is PCM WAV at 24 kHz with checksums and manifest paths relative to
the containing bank.

## Constitution Check

- Local simulation and verification work with the network disconnected.
- Provider calls require explicit execution, a key from the process
  environment, and verified allowance.
- Speech and cue tools use a capped HTTP response, one request per asset,
  and local journaling before the request.
- Git ignore rules cover generated WAVs and private metadata. The PR contains
  only tooling, fixtures, and documentation.
- Work starts from `staging` and returns through a pull request.

## Project Structure

- `voice-downloader/` contains the independent CLIs, Spanish catalog and
  standard-library tests.
- `assets/audio/` documents the local `voice/` and `sfx/` bank layout.
- `specs/001-audio-assets/` records the feature workflow and evidence.

## Design and Research

Use Eleven v4 for speech and Sound Effects v3 for cues. Requests specify
`wav_24000`. The cue converter also accepts supported PCM responses with
different widths, channel counts, and rates, and stores the original received
bytes until the normalized file and manifest are complete. This handles the
format mismatch observed while preparing the local cue bank.

For PAYG, ElevenLabs uses included credits before its prepaid balance. The
cue preflight requires enough included credits to cover its upper estimate.
The balance remains a snapshot and can change with concurrent requests from
the same account.

- [Text to speech API](https://elevenlabs.io/docs/api-reference/text-to-speech/convert)
- [Sound Effects API](https://elevenlabs.io/docs/api-reference/text-to-sound-effects/convert)
- [PAYG credit order](https://elevenlabs.io/docs/overview/administration/pay-as-you-go)
- [Audio publication terms](https://elevenlabs.io/docs/help-center/legal/can-i-publish-the-content-i-generate-on-the-platform)

## Delivery and Validation

Run the regression suite and local verification separately from the paid API.
Review the staged paths and ignore rules, and open the review PR toward
`staging`. Runtime playback, engineering CI and branch protection are
tracked by following milestones.
