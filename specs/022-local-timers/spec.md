# Local timers and active tasks

Use the normal desktop voice flow to start, list and cancel timers in Spanish.
Support digit and common spoken durations, including mixed hours, minutes
and seconds. Validate one second through 24 hours and allow up to three
concurrent timers. A bare cancellation resolves a single active timer.
When several are active, require an ID or use the matching panel button.
The existing confirmation commands retain their current meaning.

The small **Tareas activas** panel shows timer IDs and live countdowns, and
removes cancelled and expired timers. Timer state belongs to the running
desktop session. Use a monotonic clock and protect shared state between the
voice worker and the Tk thread. Consume each expiry once, display its
message immediately and send the alert through the existing audio handoff.

The Pocket TTS bank contains the eight timer phrases. Generate and install
the updated bank using the [bank procedure](../020-pocket-voice-bank/spec.md).
The expiry alert uses the local clip. A remaining-time query can narrate
the precise result through VPS speech while the local bank provides a
prompt to read the countdown if the speech service is unavailable.

## Verification

- Start and query timers through the command registry with a fake clock.
- Cover two simultaneous timers, cancellation by number, an ambiguous
  cancellation, a capacity limit and a single expiry event.
- In the desktop, check two live rows, direct cancellation, the spoken
  expiry alert and the empty state using the local bank.
