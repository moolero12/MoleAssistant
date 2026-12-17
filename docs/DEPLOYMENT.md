# Development and deployment

The Windows app owns the microphone, speakers and Windows actions. Deploy the
network services independently. Keep the API, speech and OpenClaw endpoints
bound to loopback. Windows reaches them over the `vps-codex` SSH alias.
For a new deployment, define that alias for your own server. Use your own
credentials and provider accounts. Supply audio assets and voice references
for which you have the required permissions. The desktop can still run local
commands with its prepared models when the VPS is unavailable.

## FastAPI in Docker for local development

From the repository root in PowerShell, create a private directory with a
local API token. With only this file, health, authentication and the usage
endpoint are available without provider credentials.

```powershell
$private = New-Item -ItemType Directory -Force .mole/fastapi-dev/credentials
if (-not (Test-Path "$private/api-token")) {
    uv run --locked python -c "from pathlib import Path; from secrets import token_hex; Path('.mole/fastapi-dev/credentials/api-token').write_text(token_hex(32), encoding='ascii')"
}
docker compose -f compose.api.yaml up -d --build --wait
Invoke-RestMethod http://127.0.0.1:18890/salud
$token = (Get-Content "$private/api-token" -Raw).Trim()
Invoke-RestMethod http://127.0.0.1:18890/metricas/ia -Headers @{Authorization = "Bearer $token"}
```

Use `MOLE_API_PORT` when the SSH launcher already owns port 18890. Use the
[project tests](../README.md#pull-request-checks) for calendar, speech and
provider scenarios that need simulated services. Stop the container with
`docker compose -f compose.api.yaml down`. The named volume keeps its quota
ledger.

## VPS

The existing VPS runs FastAPI, Telegram and Pocket TTS as systemd services
and OpenClaw in Docker. For a systemd API install, copy the versioned API
modules in `deploy/` to `/opt/mole-api`, and copy
`mole/vps_observability.py` as `mole_api_observability.py`. Install
`deploy/requirements-api.lock` with `pip install --no-deps -r` into the
service's Python 3.12 environment. Install [the final API entry point
drop-in](../deploy/mole-intent.conf) and [the budget state directory
drop-in](../deploy/mole-api-budget.conf) for `mole-api.service`. Keep the unit's
private account, loopback listener and existing `LoadCredential` mappings.

The alternative Linux container can use the existing VPS loopback gateways.
Prepare a directory readable by container UID 10001 with the credential
files `api-token`, `openclaw-env`, `groq-env`, `research-token`,
`decisiones.md`, `pendientes.md`, and optionally `google.json` and
`langfuse-env`. These names match the documented service credentials. The
two provider env files each contain one `NAME=value` line. Set
`MOLE_API_CREDENTIALS` to that directory. Back up the existing SQLite ledger
and keep it with the chosen deployment before switching. Free port 18890
by stopping the existing API only during a scheduled cutover, then run:

```sh
docker compose -f compose.api.yaml -f deploy/compose.api-vps.yaml up -d --build --wait
```

Verify `/salud`, the bearer check, the usage report and a read-only calendar
request. Return to the previous service if the smoke check fails. Never run
two copies using independent ledgers against the same provider account.

- [OpenClaw notes and fallback](../specs/007-vps-notes/spec.md)
- [OpenClaw web search](../specs/026-web-research/plan.md)
- [Google Calendar OAuth](../specs/023-google-calendar/plan.md)
- [Telegram service setup](../specs/029-telegram-channel/plan.md)
- [Pocket TTS service](../deploy/mole-speech.service) and [speech specification](../specs/019-streaming-speech/spec.md)

## Langfuse on the workstation

For a fresh installation, let the bootstrap generate private project keys,
database passwords and a local login. The launcher expects the default
directory and loopback port.

```powershell
uv run --locked python scripts/bootstrap_langfuse.py --email you@example.com
docker compose --project-directory .mole/langfuse-local up -d --wait
```

Use the email supplied during bootstrap and the generated
`LANGFUSE_INIT_USER_PASSWORD` in the private `.env`. Keep existing Compose
files and volumes if a local instance is already installed. On the VPS,
install the same project keys as the `langfuse-env` systemd credential with
`LANGFUSE_BASE_URL=http://127.0.0.1:13001`. The Windows launcher supplies the
reverse forward from the VPS to the workstation. Open the
[trace guide](LANGFUSE-DEMO.md) after starting M.O.L.E.

Run `docker compose --project-directory .mole/langfuse-local down` when the
dashboard is not needed. Keep the volume data private. For dependency setup,
see the [official Langfuse deployment instructions](https://langfuse.com/self-hosting/deployment/docker-compose).
