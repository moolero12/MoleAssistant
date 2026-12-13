# Implementation plan

Add a notes port to the capability registry and an optional standard-library
HTTP adapter. The existing LangGraph flow validates the empty argument model
and authorizes the operation. Enable the adapter explicitly for voice or
console sessions and feed the same result through the existing presenter.

Use the fixed FastAPI POST /peticiones contract with
{"tarea":"resumir_notas"} and the application bearer token. Expect id, ruta,
resumen and fuentes. Reject redirects and disable the system HTTP proxy for
the loopback connection. Allow the provider timeout and its server-side
fallback within a single client request. The launcher starts a loopback SSH
forward to the same API port on the VPS.

Validate routing, credentials, response handling and the text diagnostic
against the VPS. Simulate the voice capture and providers in automated tests.
