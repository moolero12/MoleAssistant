# Default Langfuse tracing in the VPS launcher

When a user runs the configured Windows VPS launcher, voice and diagnostic
turns reach the private M.O.L.E. Langfuse project without extra flags. Local
commands produce a desktop trace. Notes requests add FastAPI and the provider
attempts to that trace.

- **FR-001** Enable export by default for push-to-talk, wake, and `-Check`.
  Keep `-Observe` compatible and support `-NoObserve` for the session.
- **FR-002** Keep the existing sanitized projection and obtain credentials
  only for a verified private SSH forward.
- **FR-003** Preserve FastAPI and local metrics if the Langfuse forward or its
  credentials are unavailable. Clean up session processes and environment.

Acceptance covers the normal launch, explicit opt-out, and a telemetry setup
failure without consuming provider credits. A microphone check is separate.
