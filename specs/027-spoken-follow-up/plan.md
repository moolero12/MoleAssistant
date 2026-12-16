# Implementation and deployment

- Use the command session to preserve typed follow-ups in memory. Keep
  clarification and authorization distinct. Do not route a short answer
  as a new independent command.
- Reuse the desktop's half-duplex handoff. Record transient audio locally
  and hold the normal wake listener until the answer finishes.
- Update the private calendar routes with bounded question-and-answer
  history, keeping the legacy response when it is omitted.
- Deploy the two existing calendar modules to the VPS and restart FastAPI.
  The web research entry point imports these routes as before.
