# M.O.L.E. audio assets

- `voice/es-ES/<category>/` contains the prerecorded speech bank. The paths in
  `voice/manifest.json` are relative to `voice/`.
- `sfx/` contains the short interface cues. The paths in `sfx/manifest.json`
  are relative to `sfx/`.

Both generated banks are local assets. Keep the manifests with the WAV files
when copying them. The SFX manifest records the subscription tier at generation.
For speech, keep the subscription receipt with the download manifest as evidence
of the applicable terms.

Play the start cue before opening the microphone and the end cue after closing
it. This keeps both cues out of the captured command.
