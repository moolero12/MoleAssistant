# Pocket TTS speech bank

Generate every prerecorded Spanish line with the same Pocket TTS renderer,
Spanish model configuration and authorized Mole voice reference used by the
VPS speech service. Keep existing catalogue IDs and WAV paths so the desktop
can play routine replies offline. The separate sound-effects bank contains
interface cues.

- Preserve all 240 catalogue entries and the WAV PCM format (mono, signed
  16-bit, 24 kHz).
- Record the model revision and the voice reference and configuration
  checksums. A resumed generation validates existing entries against the
  catalogue and refuses to mix settings or voice references.
- Validate the staged bank before installing it and retain the previous
  directory for recovery.
- Keep audio, manifests, weights and voice references out of Git.

## Generate and resume

Provision the Pocket TTS speech service before generating the bank.
Run with the production Pocket TTS environment on
the VPS and make the installed speech API importable. Use a single generator
per staging directory. A separate process can be limited to two CPU cores
and 1.5 GiB while the live service handles interactive requests.

Copy `scripts/pocket_bank.py`, `scripts/voice_bank.py` and the catalogue to the
VPS job directory. Ensure the unprivileged user can write the staged output
and read the production voice configuration.

```bash
export PYTHONPATH=/opt/mole-speech HF_HUB_OFFLINE=1
/opt/mole-speech/.pocket-venv/bin/python -u pocket_bank.py \
  --catalog catalog.es-ES.json --output output \
  --models /opt/mole-speech/pocket-models
```

The batch calls the installed service's renderer and WAV encoder directly.
Repeat the same command after an interruption to reuse verified WAV files.

## Activate and restore

Transfer the completed output directory and its manifest to
`.mole/bank-pocket` on the workstation. Run with Python 3.12 from the project
directory.

```powershell
python scripts/pocket_bank.py --catalog voice-downloader/catalog.es-ES.json --output .mole/bank-pocket --install assets/audio/voice --backup .mole/voice-backup-before-pocket
python scripts/pocket_bank.py --catalog voice-downloader/catalog.es-ES.json --output assets/audio/voice --validate
```

To restore the previous bank, close the assistant, move the current voice
directory to a new path under `.mole/` and move the backup to
`assets/audio/voice`.
