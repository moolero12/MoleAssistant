# Telegram deployment and private pairing

Deploy the Python application to `/opt/mole-telegram`. Install the locked
voice dependencies into its virtual environment. Prepare the pinned
multilingual models `small` and `base` under `models/`, using `small`
for ordinary speech and `base` for spoken confirmations.

Use the system account `mole-telegram`, a private state directory
`/var/lib/mole-telegram`, and `deploy/mole-telegram.service`. Copy the
configuration helper into `/opt/mole-telegram/configure-telegram.py`.
The service polls Telegram for incoming updates and calls FastAPI over
loopback. It requires the web research and spoken follow-up APIs.

1. In Telegram, ask the official **@BotFather** to create a bot with
   `/newbot`. Give the bot a name and a username ending in `bot`.
2. From PowerShell, run the interactive configuration helper.

   ```powershell
   ssh -t vps-codex '/opt/mole-telegram/.venv/bin/python /opt/mole-telegram/configure-telegram.py'
   ```

3. Enter the token at the hidden prompt. Open the private link shown in
   the terminal and press **Start** before the fifteen-minute code expires.
4. Send «¿Qué tengo mañana?» and then a voice note saying «Resume las notas
   del proyecto». Verify both replies appear in the same private chat.

The configuration helper verifies the token with Telegram and starts the
service after saving the credential. The setup expects a bot with no webhook.
