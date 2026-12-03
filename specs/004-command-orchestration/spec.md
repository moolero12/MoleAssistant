# Command orchestration

Interpret a single local Spanish command using deterministic aliases and a
typed LangGraph pipeline. A command may greet, list capabilities, open the
allowlisted browser, Calculator or Visual Studio Code, adjust or mute the
default playback endpoint, cancel, return to standby, or close the assistant.

- Use the same typed arguments, capability registry and permission checks
  for language routing and LangChain tools. Unknown, malformed and denied
  requests never reach Windows. No shell, arbitrary paths or network provider.
- Closing the assistant requires a fresh, session-local confirmation.
  Cancellation, expiry or an intervening command invalidates it. A tool call
  cannot supply an approval.
- Return Spanish text and a prerecorded clip ID for known replies. Windows
  failures return a safe explanation without exposing raw input or paths.
- Expose a text diagnostic entry point and connect the voice engine after it
  reaches staging. Recognition and Windows execution remain separate adapters.

Verification covers natural variants, compound or unregistered commands,
invalid arguments, denied actions, cancellation, confirmation expiry, missing
applications and adapter failures. Out of scope are wake word, external
integrations and telemetry.
