# M.O.L.E. voice downloader

The active speech bank can be generated with
[Chatterbox](../specs/015-chatterbox-voice-bank/spec.md). Use a separate
`--output` directory for any ElevenLabs batch when Chatterbox is active.

Generate and download 240 prerecorded responses in Castilian Spanish with the
Eleven v4 text-to-speech API. The downloader uses Python 3.12 or later and the
standard library. Run the commands from this directory.

## Plan the downloads

```powershell
python download.py --pack all
python download.py --pack essential
python download.py --clip startup.ready
```

These commands run offline and show the number of pending requests, characters
and estimated credits. The current catalog contains 60 essential clips (1,727
characters), 120 extended clips (3,990 characters) and 60 clips for future
capabilities (1,933 characters). The standard-rate estimate for all 240 clips
is 7,650 credits. The account check reports the estimate used during execution.

Edit `catalog.es-ES.json` in UTF-8. Keep clip IDs stable because M.O.L.E. can refer
to them when selecting replies. The `register` field marks optional `sir`
variants. Use `--catalog PATH` for a separate catalog. Include the
`startup.ready` sample in its `essential` pack.

## Download an approved batch

Set your custom voice ID and enter the API key in PowerShell 7 when prompted.
The key needs permission to synthesize speech and read the voice, models and
account quota.

```powershell
$env:ELEVENLABS_VOICE_ID = '<your ElevenLabs voice ID>'
$env:ELEVENLABS_API_KEY = Read-Host -MaskInput 'ElevenLabs API key'
```

For example, after approving the essential pack with its standard-rate limit:

```powershell
python download.py --pack essential --execute --max-credits 1727
```

The program asks for confirmation before making a billable request. It saves
`startup.ready` first and pauses for you to listen. Open the WAV in another
terminal or in File Explorer, then approve the sample in the downloader.

```powershell
Invoke-Item ..\assets\audio\voice\es-ES\startup\startup.ready.wav
```

To approve just the sample first, use `--clip startup.ready --execute
--max-credits 14`. Its credits are included in the essential estimate. Reuse
the chosen voice ID and output directory for subsequent batches. The downloader
uses the saved voice settings from your account and pauses if the reported cost
differs upward from the estimate or is unavailable. The account balance is a
snapshot and can change if other requests use the same subscription.

## Download interface cues

The separate Sound Effects v3 downloader uses an API key with Sound Effects
and subscription access. It supports a Free account or a Pay As You Go account
with enough included credits to cover the upper estimate for the batch.
Its default action shows the estimate, and `--execute` generates the eight
cues for use in the local prototype.

```powershell
python download_sfx.py
python download_sfx.py --execute
python download_sfx.py --validate
```

The cues and their manifest are saved under `assets/audio/sfx/`.

## Verify and reuse the audio

```powershell
python download.py --validate --pack essential
python -B -m unittest -v
```

The WAVs are stored in `assets/audio/voice/es-ES/<category>/` as 24 kHz, 16-bit
mono PCM. The manifest at `assets/audio/voice/manifest.json` maps each ID to its audio file and records the
text, voice, model, format, duration, SHA-256 and ElevenLabs request and cost
metadata when available. Keep the manifest with the WAVs. Both validation and
playback work offline. The generated bank is ignored by Git.

## Resume an interrupted batch

Repeat the same command after checking its updated estimate. Verified files
with matching metadata are reused. The downloader will stop if the previous
request may have been processed. Check your ElevenLabs history for the clip
named in the terminal before continuing.

If you can retrieve the matching 24 kHz, 16-bit mono WAV, import it locally:

```powershell
python download.py --recover-wav "C:\path\to\matching-clip.wav"
```

If you verify that the request neither generated audio nor incurred a charge,
use `python download.py --clear-pending` and confirm. This resolves the pending
record locally. The next generation attempt still requires an approved budget.
