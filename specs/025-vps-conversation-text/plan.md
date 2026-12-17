# VPS wiring

Install `deploy/conversation_text.py` next to `/opt/mole-api/app.py`
and import `VOICE_STYLE` and `conversation_text` from that module. Append
`VOICE_STYLE` to the shared notes `PROMPT`. In `validated_summary`, return
`conversation_text(text)` after checking the source citations. Both provider
paths use this validator before serializing the notes response. Apply these
hooks to future free-form endpoints before returning user-visible text.

Validate ordinary prose, tables with citations and the private live notes
endpoint. Keep the existing provider routing and response schema.
