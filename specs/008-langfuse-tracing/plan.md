# Implementation plan

Deploy Langfuse in a separate Compose project with a loopback web port and
container memory limits for the shared demo VPS. Keep the datastore ports
internal to Compose. Use the existing SSH alias to reach the dashboard and
the application.

Start the desktop observation when a turn starts and reuse its trace and
span IDs in the standard traceparent header on the authenticated notes
request. Export the existing, text-free timing projection on completion.
Add explicit FastAPI and provider observations in the same trace. Use a
dedicated tracer and record model and numeric usage when known. Leave
provider-native instrumentation disabled for the demo.

Use the existing Langfuse HTTPS policy by default. Allow the exact loopback
address only when explicitly selected by the private VPS launcher, which
starts and verifies its own forward.

## VPS deployment

The private Compose project lives in `/opt/mole-langfuse`. The available
official v4 images were pinned by digest and reported version 4.97.0.
Only the web port is bound to the host at `127.0.0.1:13000`. This is a
bounded single-operator demo deployment.

FastAPI uses its isolated `.venv-observability`, driven by a systemd
drop-in. The deployed module `/opt/mole-api/mole_api_observability.py`
comes from `mole/vps_observability.py`. The authenticated notes handler
wraps calls with `observe_request` and the bounded provider functions with
`observe_provider`. Credentials are loaded by systemd from a root-owned
file. The notes service still listens at `127.0.0.1:18890`.
