# Desktop identity and full-screen presentation

See the [desktop style guide](../../docs/STYLE-GUIDE.md) for design rules and the
implemented palette, typography and icons.

- **FR-001** Give the conversation window an original visual identity for a
  voice assistant. Keep the primary voice control and the transcript legible
  from a presentation display and at the supported minimum window size.
- **FR-002** Give the app its own window icon. Provide a multi-size Windows ICO
  and raster graphics for the native interface. Load assets relative to the
  source package, independently of the working directory.
- **FR-003** Display capture, activation, processing and playback with distinct
  visual signals and readable labels. Preserve Markdown and per-message audio
  controls.
- **FR-004** Allow full-screen entry and exit with an on-screen control and
  F11. Escape exits full screen. Restore the native window without resetting
  the conversation, wake settings or playing audio.

## Verification

- Inspect the normal and full-screen layouts with a synthetic conversation.
- Confirm the title-bar icon, native full-screen state, restoration and retention
  of the transcript, plus the minimum-width layout and text contrast.
