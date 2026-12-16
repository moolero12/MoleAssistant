# Local Langfuse with distributed tracing

- **FR-001** Host the dashboard and datastore on the Windows workstation.
  Bind the dashboard to loopback and keep credentials outside Git.
- **FR-002** Join the desktop, FastAPI and OpenClaw observations under one
  trace ID using a private SSH reverse forward. Keep payloads out of traces.
- **FR-003** Retire the VPS containers only after a successful live trace
  in the local instance. Preserve the remote volumes for recovery.

## Workstation operation

The deployed Compose files, generated credentials and ClickHouse settings
live under `.mole/langfuse-local/`. Start Docker Desktop and run
`docker compose --project-directory .mole/langfuse-local up -d --wait` from
the repo root when the services are stopped. The stack uses Langfuse 4.97.0.
The Git repository tracks application wiring. The workstation stores the
private deployment and its named volumes.

The dashboard is `http://127.0.0.1:13000`. The Windows launcher routes the VPS
loopback port 13001 to the local dashboard while M.O.L.E. runs. The VPS
exporter reads that endpoint and the local project keys from its systemd
credential. When the workstation or tunnel is unavailable, the notes feature
still runs and remote observations cannot reach the local dashboard.

The old VPS stack can be restarted with `docker compose up -d` from
`/opt/mole-langfuse`. The previous FastAPI observability module and credential
are kept as `.before-local` copies next to the active files. Restoring those
copies and restarting `mole-api` routes back to the remote stack.

## Verification

The diagnostic desktop turn returned the live OpenClaw result. The local
Observations API returned `mole.turn`, `mole.fastapi.notes` and `mole.openclaw`
with one trace ID, matching parent IDs and blank input and output fields.
The VPS Langfuse services then stopped with their volumes preserved.
FastAPI stayed active, OpenClaw stayed healthy and local Langfuse passed
its health check. The diagnostic used text input.

## Trace presentation

Export timed observations for client phases, keep deferred narration under
its originating turn, and correlate the VPS request with the client phase
that made it. Identify each VPS route, provider role and calendar operation
with bounded metadata. Authorized Telegram messages can use the same private
export route. See the [demonstration guide](../../docs/LANGFUSE-DEMO.md).

- **FR-004** An explicitly enabled desktop demo can show the approved wording
  of a daily calendar query and the date, returned count and pagination flag
  based on its real response. Export these fields only to local Langfuse.
  Leave event details, write requests and local metrics outside this projection.
