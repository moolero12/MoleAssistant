# Implementation plan

- Add a bounded lookup to the private calendar entry point. Reuse its token,
  the owner scope and the calendar agent. Keep candidate details out of prompts
  and observability.
- Snapshot the event in the one-use draft store and use a conditional delete.
- Use the existing half-duplex handoff to open one short capture without a
  wake phrase. Route this capture exclusively through pending confirmation.
- Verify provider conditions and capture order with fakes. Exercise the live
  preview separately from any account-changing action.
