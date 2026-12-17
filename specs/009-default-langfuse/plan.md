# Implementation plan

Use the configured VPS launcher's existing SSH authentication as the boundary
for private export. Open and verify FastAPI and Langfuse forwards separately
so telemetry cannot prevent notes requests. Keep the existing local JSONL
recorder as the fallback. Record the setup outcome before invoking the same
voice or console entry point.

Direct Python sessions retain their explicit flags. The shared recorder and
provider tracing from milestone 008 remain responsible for sanitization and
correlation. This uses the existing optional telemetry extra and requires no
changes to the VPS or provider budget.
