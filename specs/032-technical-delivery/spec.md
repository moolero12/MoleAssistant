# Technical delivery evidence and provider quotas

## Requirements

- **FR-001** Every FastAPI request to Groq, OpenClaw or the separate web-search
  gateway reserves one allowance for that provider before network I/O.
  At exhaustion or when state is unavailable, the application skips the
  call. A reservation remains spent after an uncertain result or restart.
- **FR-002** Expose authenticated UTC-day aggregates for allowed, blocked,
  failed and unresolved provider attempts, available reported tokens and
  mean latency. Store only provider names, counts, timings and dates.
- **FR-003** Version the FastAPI image and Compose setups for local Docker
  development and optional VPS use. Provide a workstation Langfuse bootstrap
  that generates its own secrets and preserves existing installations.
- **FR-004** Provide an indexed delivery guide, a prototype privacy notice
  and clear AI identification in the desktop and Telegram interfaces.

## Plan and verification

Use the shared FastAPI transport for the quota decision. Use a transaction
and a conditional SQL update to prevent concurrent requests exceeding the
allowance. Keep the existing provider fallback behavior. Verify concurrent
reservations and interrupted calls with temporary state, and verify
external data guards with simulated adapters. Validate the Docker build
with synthetic credentials and budgets of zero. Validate the VPS deployment
by reading usage and performing a deterministic read-only query.

Docker serves the private gateway. Voice capture and playback remain
native to Windows. Existing VPS services can continue running under
systemd. Presentation and video are separate delivery artifacts.
