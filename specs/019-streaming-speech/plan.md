# Implementation and VPS operation

1. Reuse the SSH forward, bearer credential and audio playback worker. Start
   playback only after Tk has rendered the text. Keep the notes routing and
   the local clips on their current paths.
2. Run Pocket TTS 4.0.1 and CPU PyTorch 2.8.0 in
   `/opt/mole-speech/.pocket-venv`, with FastAPI 0.168.1 and Uvicorn 0.57.0.
   The service loads its model and voice state once at startup.
3. Provision the official Spanish cloning checkpoint from
   `kyutai/pocket-tts` at revision
   `3e82814a68665eec246ff649b14c71331f955c06` and the tokenizer from
   `kyutai/pocket-tts-without-voice-cloning` at revision
   `4e1e0a3e611c51c0b4ed8174fc10f32a54644303`. Both files are under
   `languages/spanish/` in their respective repositories. An authorized
   operator downloads the gated checkpoint. The service itself runs offline.
4. In `/opt/mole-speech/pocket-models`, keep the checkpoint, tokenizer and
   approved `mole-authorized-reference.wav` readable by the service group.
   Copy Pocket TTS's bundled `spanish.yaml`, set `weights_path` and
   `flow_lm.lookup_table.tokenizer_path` to those local files, and set
   `weights_path_without_voice_cloning` to null.
5. Install the private speech API and systemd unit from `deploy/`. Save the
   current Python entry point and systemd unit together before replacement.
   Reload systemd and restart the speech service. A POST without credentials
   to `http://127.0.0.1:18891/voz/stream` should return HTTP 401. On startup
   failure, restore both backups and restart the previous service.
6. Verify incremental playback on Windows and check legacy WAV, access
   control and availability after a cancelled stream.
