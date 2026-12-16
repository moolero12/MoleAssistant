# Voice web research

The user can say «Busca en internet las novedades de FastAPI» from the
normal Windows launcher. Local commands retain precedence. M.O.L.E. displays
a short Spanish answer and the source titles and URLs. It narrates the
answer and leaves the URLs on screen.
Remove provider envelopes from result labels and excerpts before returning
sources or preparing the summary. If a label repeats the URL, show it once.

The VPS makes one public search through OpenClaw and one bounded synthesis
using Groq. The model receives only the query and search excerpts, and can
reference only their assigned IDs. If the search or validation fails,
M.O.L.E. reports that it could not verify an answer.

## Verification

- Check natural Spanish routing and stable priority for local and calendar
  actions.
- Reject unsupported IDs, model-generated URL references and empty searches.
- Run one public query through the real VPS and verify that the notes and
  calendar API routes remain available.
