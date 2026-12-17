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
- Expose a text diagnostic entry point and an opt-in command mode in the
  voice window. Recognition and Windows execution remain separate adapters.

Verification covers natural variants, compound or unregistered commands,
invalid arguments, denied actions, cancellation, confirmation expiry, missing
applications and adapter failures. Out of scope are wake word, external
integrations and telemetry.

## Counter-Strike launch

The local application allowlist includes the installed Steam edition of
Counter-Strike (app ID 730). «Abre el CSGO», «Abre el CS2» and «Abre el
Counter» should resolve to the same typed application without an LLM call.
The adapter passes a fixed app ID to Steam and returns a Spanish error if
Steam is unavailable. Verify routing and the fixed launch arguments with a
fake process and verify game startup separately on Windows.
