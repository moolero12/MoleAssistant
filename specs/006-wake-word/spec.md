# Wake phrase

Offer optional foreground activation with «Oye, Mole» using a local Spanish
detector. Push-to-talk remains available in the same window and by default.

- Arm listening only after explicit interaction in a focused window. Show
  when the mic is open and offer an immediate disarm control. Focus loss,
  disarm, device error and window close stop wake listening.
- Match the complete standalone wake phrase. Close the listening stream
  before the cue and capture a separate, bounded command. Suspend wake
  detection until capture, processing and reply playback have finished.
- Load an explicitly provisioned, pinned Spanish model with no credentials
  or network during detection. Persist neither audio nor text heard while
  waiting. A missing model or capture fault leaves manual mode available.
- Provide offline labelled-WAV evaluation for misses, false activations and
  negative listening duration. Compare synthetic positives, similar phrases,
  normal speech and silence. Keep wake activation opt-in until live speakers
  and representative noise have been tested.
