# Chatterbox speech bank

Generate the existing `es-ES` catalogue with the approved Chatterbox profile
and deploy it as a complete machine-local bank. Use the authorized reference
clip already installed in the VPS pilot. Keep the existing bank available for
rollback and keep WAVs, references and manifests out of Git.

- **FR-001** Preserve every catalogue ID, text, register and relative WAV path.
- **FR-002** Apply profile A and record the engine, reference checksum and clip
  checksums in the manifest. Reuse verified clips when restarting a batch.
- **FR-003** Verify catalogue completeness, checksums and WAV format before
  activating the new bank. Preserve the old directory and restore it if the
  second rename fails.
- **FR-004** Playback continues to use the local manifest and WAV files. The
  regeneration dependencies remain in the isolated VPS pilot.

## Generate and resume

Use the isolated `/opt/mole-tts-pilot/chatterbox-es-es` environment with the
official Spanish (Spain) demo code at revision
`f7991c03de6130583b1f103477d139de96329994`. Its regional weights are pinned in the
generator. The model directory and the authorized WAV stay on the VPS. Profile A
uses exaggeration `0.4`, temperature `0.65`, guidance weight `0.5`, and seed `1234`.

Copy `scripts/chatterbox_bank.py`, `scripts/voice_bank.py` and
`voice-downloader/catalog.es-ES.json` to
the pilot directory. Run against a staging directory as the pilot's unprivileged
user. Keep one generator per output directory. Reserve enough RAM for the
measured peak of about 4.7 GiB and cap CPU usage on shared hosts.

```bash
export PYTHONPATH="$PWD/upstream/chatterbox/src" HF_HOME="$PWD/hf-cache"
flock -n "$PWD/bank-profile-a.lock" taskset -c 0,1 .venv/bin/python -u chatterbox_bank.py \
  --catalog catalog.es-ES.json --output bank-profile-a \
  --models models --reference models/mole-authorized-reference.wav
```

Repeat the same command after an interruption. Every saved entry is checked
against its text, WAV and checksum. The current installation ran as the transient
`mole-voice-bank-a` systemd service. Inspect its log with
`journalctl -u mole-voice-bank-a -o cat --no-pager`.

## Activate and restore

Copy the completed `bank-profile-a` directory to `.mole/` on the workstation.
From the project directory, use Python 3.12 to validate the staged bank and
back up the active bank on the same volume before activation.

```powershell
python scripts/chatterbox_bank.py --catalog voice-downloader/catalog.es-ES.json --output .mole/bank-profile-a --install assets/audio/voice --backup .mole/voice-backup-before-chatterbox
python scripts/chatterbox_bank.py --catalog voice-downloader/catalog.es-ES.json --output assets/audio/voice --validate
```

To roll back, close M.O.L.E., move `assets/audio/voice` to an unused directory
under `.mole/`, and move `.mole/voice-backup-before-chatterbox` to
`assets/audio/voice`. Keep both manifests alongside their clips. The separate
`assets/audio/sfx/` bank holds interface cues.
