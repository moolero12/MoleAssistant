# Streaming speech in Mole's voice

The Windows app shall render the complete Markdown reply first, then play the
narration automatically. Known replies play from the local bank, and dynamic
replies play as the private VPS returns audio. The notes provider and the written
result are independent of speech availability.

- **FR-001** While reading a reply, the window offers a stop control.
  After playback it offers replay. A transport or playback failure keeps the
  written result and offers an audio retry without repeating the action.
- **FR-002** Wake listening and push-to-talk cannot open a microphone stream
  while speech playback owns the output. Closing the window cancels playback.
- **FR-003** The authenticated, loopback-only speech service streams signed
  little-endian 16-bit mono PCM at 24 kHz. Production uses the official
  Spanish Pocket TTS model conditioned on the existing authorized Mole WAV.
- **FR-004** A warmed server starts sending audio before completing synthesis.
  The Windows client starts playback after buffering up to three 80 ms blocks
  and neither end writes response audio to disk.
- **FR-005** The buffered WAV endpoint remains compatible with existing clients.
  The server processes one synthesis at a time and bounds input, output and
  synthesis time. Client disconnects release the model slot.
- **FR-006** Both speech requests use a separate narration string. Convert
  headings, list items, dates and times to Spanish phrasing with clear pauses.
  Keep the displayed response and the order and meaning of the spoken content.
  Expand numeric days and years when a date already includes a month name,
  such as `17 de diciembre`.
  Spell out isolated numbers, decimals and dotted versions for speech.
  Keep the exact written form on screen.
  Read a clock time such as `23:59` as “once y cincuenta y nueve de la noche”.
  When a colon follows the time in a list, use a pause before the event title.
  Keep paragraph pauses and associate spoken table values with their column
  headings. Expand common amounts and units without changing their values.
  Use the visible label for a Markdown link. For a bare web URL, read its
  hostname and leave the full destination available in the displayed text.

## Acceptance

- Render the conversation Markdown before the first device write with the
  real Windows client.
- Send at least 45 seconds of generated speech through the private SSH forward.
  Start device playback within two seconds of rendering the text and report
  device underflows.
- Verify that stopping, transport failure and unavailable audio do not rerun
  the action or remove the reply.
