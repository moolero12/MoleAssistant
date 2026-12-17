# Voice access to the VPS notes summary

## Scenario

With the optional VPS connection enabled, a Windows user holds to talk and
says «Resume las notas del proyecto». The window shows the Spanish summary,
the source filenames, and the route reported by FastAPI.

## Requirements

- **FR-001** Route approved complete Spanish phrases to the registered
  read-only notes capability. Keep local commands, the confirmation flow and
  unknown phrases independent of the remote service.
- **FR-002** Send one authenticated POST with the fixed task identifier.
  FastAPI owns provider selection and may return OpenClaw or direct Groq.
  Audio, transcripts and provider credentials stay out of the request.
- **FR-003** Present the result as scrollable text. Handle auth failures,
  unavailable service, timeouts and invalid responses without client retries.
- **FR-004** Provide a Windows launcher using the existing SSH alias, with
  host verification and local-only forwarding. Use the FastAPI credential
  only for the child process and close the tunnel on exit.

## Acceptance

- A simulated recognized phrase delivers the cited remote reply. Both route
  labels are preserved and a local phrase makes zero remote calls.
- The Windows diagnostic command reaches the actual VPS via the launcher
  and returns the cited notes summary. An on-device microphone check is
  recorded separately.
