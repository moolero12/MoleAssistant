# Dynamic spoken replies

- **FR-001** Play the installed audio for known replies, including offline use.
- **FR-002** Speak reply text when the clip is missing or the reply is generated
  at runtime. Speak the notes summary itself and keep its route and sources in
  the written result.
- **FR-003** Run the same Spanish Chatterbox voice and profile A on the VPS.
  Windows uses the normal launcher and plays PCM WAV through its existing
  output device. Preserve the half-duplex microphone contract.
- **FR-004** A speech failure must preserve the text and must not retry the
  original action. The service is loopback-only, authenticated, and bounded.
  Speech inputs and results must stay out of logs, traces and persistent storage.
- **FR-005** Play the local waiting clip after authorization and before a
  notes request reaches its provider. Send the spoken reply once and play it
  as one WAV. Reuse recent audio in memory and record sanitized timings.

## Runtime

The normal Windows launcher opens a second private SSH forward on port 18891.
The notes API remains at 18890. The client presents written content as soon as
the command finishes, and the conversation window offers the generated WAV from
memory for manual playback while the microphone remains closed. See the
[conversation interface](../017-conversation-interface/spec.md). Other dynamic replies use the waiting clip when
synthesis starts. Closing the
window uses the voice session's normal worker shutdown. A stalled request is
bounded by the request timeout.

The dedicated FastAPI service uses the same server-side token as the notes API
and binds to `127.0.0.1`. It accepts up to 16,000 characters and handles
one request at a time, with an inference deadline. It passes short replies
directly to Chatterbox. For replies above 320 characters, it groups text on the
server and joins the resulting PCM into one WAV to stay within the model's
token budget. It keeps at most 24 WAVs of up to 2 MiB each for reuse, with a
ten-minute expiry for lookup. Raw text is not retained as a cache key.
The service writes no speech texts or generated WAV files to disk.

## Deployment

Provision `/opt/mole-speech` with the Chatterbox es-ES demo code and CPU weights
from the [voice bank procedure](../015-chatterbox-voice-bank/spec.md). Keep the
authorized reference at `models/mole-authorized-reference.wav`, readable only
by root and the service group. Copy `deploy/speech_api.py` to `/opt/mole-speech`.
Use a private Python 3.12 environment with the pilot's Chatterbox dependencies,
FastAPI `0.168.0` and Uvicorn `0.56.0`. Install `deploy/mole-speech.service` as a
systemd unit and use the `mole-speech` system account without a login shell.
The unit reads `/etc/mole-api/api-token` through systemd credentials and caps
CPU and memory separately from the notes API. Leave port 18891 on loopback.

Verify an unauthenticated request is rejected and an authenticated request
returns mono 16-bit PCM at 24 kHz. Repeat the same text to verify in-memory
reuse. Use an ordinary local command to check the bank and a notes result to
check dynamic rendering. Stop `mole-speech` to reproduce an audio service
failure while the written result remains available.
