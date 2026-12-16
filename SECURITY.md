# Security

Report a suspected vulnerability privately to the repository owner through
the project's agreed contact channel. Include the affected commit, component,
observed behavior and impact. Keep tokens, personal data and private voice
material out of public issues.

The Windows client uses an explicit capability registry. FastAPI and Pocket
TTS require a bearer token on private endpoints. Google Calendar writes
require an approved draft. The OpenClaw notes agent has workspace-only read
access. The web agent has a separate workspace and only the search tool.
Provider results are treated as untrusted, and model-proposed actions pass
registration, validation and confirmation before taking effect.

See the [delivery evidence](docs/DELIVERY.md) and [privacy notice](docs/PRIVACY.md).
