# Voice engine plan

Use a focused Tk window for hold-to-talk. A worker owns the microphone and the recognizer. Cancel on focus loss and discard cancelled audio. Close the stream before the optional capture-end cue or transcription. Return results to Tk through a queue.

Use SoundDevice with the selected device's native rate for bounded PCM capture. Keep PCM in an in-memory WAV so Faster Whisper can resample it. Use CPU INT8 and the bundled Silero VAD. Load a previously provisioned model by local directory and require its tokenizer to avoid an implicit upstream request.

Expose device enumeration, format diagnostics, explicit model provisioning, local WAV transcription, and bank playback through a single CLI. Keep audio adapters isolated and test coordination with fakes. Compare base and small on the same local diagnostic input when models can be provisioned.
