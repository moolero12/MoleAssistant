# Presenting M.O.L.E. traces

Start Docker Desktop. If Langfuse is stopped, start it from the repository root.

```powershell
docker compose --project-directory .mole/langfuse-local up -d --wait
.\mole.ps1
```

Open [local Langfuse](http://127.0.0.1:13000), sign in and open the M.O.L.E.
project. Keep the desktop app running so its private SSH reverse forward can
carry FastAPI and Telegram observations to the workstation.
If remote bars appear ahead of their parents in the timeline, synchronize
the workstation clock in Windows **Settings → Time & language → Date & time**.
The observation tree uses parent IDs, so it remains valid even when clocks
are slightly out of sync.

## Follow a request

1. Say «Oye, Mole, resume las notas del proyecto». Wait for the text and voice.
2. In **Tracing**, filter **Name** to `mole.turn` and select the most recent
   result. Refresh after a few seconds if the remote observations are still
   arriving.
3. Expand `mole.phase.execution` and `mole.fastapi.notes`. Select a child
   to show its duration and metadata. `mole.openclaw` shows the gateway call.
   If that call fails, `mole.groq_directo` shows `role=fallback` for the backup
   attempt. Direct Groq generations show model and token counts when available.
4. Open `mole.narration` in the same trace. `mole.phase.synthesis` measures
   the wait for the first PCM audio block when using Pocket TTS. Playback
   covers the full audio operation. A local clip needs no synthesis.
5. Say «¿Qué tengo mañana?» for a second example. Expand
   `mole.fastapi.calendar.list`, then `mole.calendar.local_date` and
   `mole.google_calendar.list` to show the direct, read-only path.

### Show input and output on a live calendar request

Close M.O.L.E. and restart it with `.\mole.ps1 -CalendarDemo` while Docker
Desktop and local Langfuse are running. Ask «¿Qué tengo mañana?» or «¿Qué
eventos tengo hoy?». Select the new `mole.turn` and expand
`mole.phase.execution → mole.calendar.demo_exchange`. In **Preview**, the
input shows the spoken question and the output shows the actual date, number
of returned events and whether more events are available. FastAPI and Google
Calendar are visible below this exchange.

The demo only captures those daily read questions and their safe summary.
Event titles, times, guests and free-form requests stay private. Demo traces
remain in local Langfuse when M.O.L.E. closes. Restart with `.\mole.ps1`
to stop recording the additional fields.

For Telegram, send the same request to the paired bot and filter by
`mole.telegram`. Voice messages include capture and transcription.

```mermaid
flowchart TD
    Turn["M.O.L.E. turn"] --> Voice["Capture and transcription"]
    Turn --> Intent["Intent, validation and authorization"]
    Turn --> Execute["Execution"]
    Execute --> API["FastAPI · notes"]
    API --> OpenClaw["OpenClaw · primary"]
    API -. "If the primary fails" .-> Groq["Groq · fallback"]
    Turn --> Narration["Narration"]
    Narration --> Playback["Playback"]
    Playback --> Speech["Pocket TTS · first PCM block"]
```

One trace ID connects all included observations. Each observation measures its
own operation. The OpenClaw observation measures the gateway request from
FastAPI. It covers the external call as a whole. Metadata contains fixed routes,
registered capabilities, outcomes, timings and available token counts. Audio,
transcripts, prompts, notes, calendar events and Telegram identifiers are excluded.

## Telegram on the VPS

The optional `deploy/mole-telegram-langfuse.conf` drop-in loads the same systemd
credential as FastAPI. Install the pinned Langfuse SDK from the project's
telemetry extra in the Telegram environment before applying the drop-in. The
bot can still serve requests if the workstation or tunnel is unavailable.
