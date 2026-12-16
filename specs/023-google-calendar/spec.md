# Google Calendar through OpenClaw

For a simple agenda request for today, tomorrow or the day after tomorrow,
FastAPI queries that local day only. It uses midnight to the next midnight
in Europe/Madrid, including on daylight-saving transition days.

M.O.L.E. recognizes requests such as «¿Qué tengo mañana?» and «Agenda una
reunión mañana a las diez durante media hora». FastAPI asks the dedicated
OpenClaw calendar agent to interpret the utterance in Europe/Madrid. The
agent returns a structured date range, a timed event draft, or a request for
more information. Local commands retain precedence.

FastAPI reads the authorized primary calendar for an agenda request. For a
new event it shows the title, start, end and destination before offering
confirmation. An explicit affirmative reply confirms the same draft. The
draft expires and can be consumed only once. If Google does not confirm the
write, M.O.L.E. asks the user to check their agenda. A request can cover
up to 31 days and shows up to ten results.

The integration uses the existing private SSH tunnel. The OpenClaw agent
receives the calendar utterance, the current time and the selected
operation. FastAPI holds the Google authorization and makes the API calls.
The first release covers personal timed events in the primary calendar.

## Acceptance

- A calendar query returns an agenda and cannot write an event.
- A draft shows the details before writing. Cancellation and duplicate
  confirmations cannot create an event.
- The private routes require M.O.L.E. authentication. Existing notes and
  local commands continue to work.
- The owner grants Google authorization. Test account data is simulated
  until that authorization is configured.
