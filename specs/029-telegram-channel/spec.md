# Private Telegram channel

The owner may send a text message or a voice note of up to thirty seconds
to M.O.L.E. in a private Telegram chat. The bot transcribes voice notes on
the VPS, invokes the same command session and replies with text and source
URLs. Calendar notes, web research, and calendar actions use the existing
FastAPI routes. An answer to a clarification or confirmation uses the chat's
pending session. Local Windows actions are excluded from this channel.

Pair an individual chat by means of a randomly generated, expiring, single-use
code. Ignore groups, strangers and stale updates before downloading media.
Keep the bot token and pairing data on the VPS. Voice notes remain in memory
for transcription. Persist the incoming update checkpoint before processing
it to prevent a service restart from replaying an action. A crash between
checkpointing and sending the answer can lose that answer. Pending dialogue
state expires in memory and clears on service restart.

## Verification

- Pairing rejects groups, incorrect codes and stale updates.
- Text and voice use one calendar session and duplicate confirmations are
  consumed only once.
- A voice note accompanies a simulated Telegram update and is transcribed
  on the VPS with the real local model.
- The final private chat test requires the owner's bot token and pairing.
