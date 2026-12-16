# Deployment and verification

Install the files in `deploy/project-notes/` under
`/opt/mole-openclaw/notes` with the existing read-only file permissions.
Restart FastAPI so its systemd credentials use the same files as OpenClaw.
Install the updated calendar module alongside them. Verify a notes summary
with both citations and a calendar preview that explicitly asks to save.

Deploy the Python application to the existing Telegram service and verify
its help output using a simulated incoming message. Render the catalogue
entry for `help.capabilities` with the deployed Pocket TTS voice and update
the machine-local manifest and WAV together, preserving their previous
versions. Verify the complete bank with the existing validator.
