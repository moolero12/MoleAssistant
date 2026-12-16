# Deployment

Install `deploy/intent_entry.py` next to the existing private FastAPI
modules. Install `deploy/mole-intent.conf` as
`/etc/systemd/system/mole-api.service.d/zzzz-intent.conf`, after the research
drop-in. Reload and restart FastAPI. The module imports the existing
research, calendar and notes entry points and uses the existing Groq
credential. It introduces no public listener.

Use the new desktop launcher flags and deploy the same Python package to the
Telegram service. The fallback runs only for unresolved requests in the
active channel, and the VPS receives the text and the allowed route names.
