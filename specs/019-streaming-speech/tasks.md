# Streaming speech tasks

- [x] Add authenticated PCM streaming and retain buffered WAV compatibility.
- [x] Use offline Pocket TTS with the authorized Mole reference on the VPS.
- [x] Start automatic, cancellable desktop playback after rendering the text.
- [x] Cover partial PCM playback and cancellation with client tests.
- [x] Verify and record long playback on Windows and private API behavior.

## Verification

The Windows conversation window rendered a synthetic 157-word reply and
automatically played 55.52 seconds of Pocket TTS audio from the VPS through
the SSH forward and default PortAudio output. The first device write came
271 ms after rendering the text. PortAudio reported zero output underflows.
The test supplied the transcript and reply as fixtures to isolate the
narration path.

The private HTTP smoke test verified rejection without credentials and with
empty text, exclusive synthesis, release after a client disconnect and a
valid mono 24 kHz WAV from the legacy route.

The Windows push-to-talk test injected the transcript «Hola», displayed the
reply and started its Pocket TTS bank clip through the default output device.
A second run invoked the stop button during the clip and confirmed that replay
became available. A controller test verifies that wake detection stays paused
until narration releases the output.
