# Private web research deployment

Install the research Compose file and initial OpenClaw config under
`/opt/mole-research`. In its separate state volume, install the pinned
`@openclaw/parallel-plugin@2026.12.13` before provisioning credentials.
Set the provider to `parallel-free` and enable only the `web_search` tool
for the research agent. Validate the OpenClaw config with the installed
version. Give the gateway its own token in `gateway.env` and load that same
token through `/etc/mole-research/token` into the FastAPI systemd unit.
The search gateway binds only to the VPS loopback interface and has no
mounts from the primary gateway.

Install `research_entry.py` and `research_service.py` next to the existing
FastAPI modules. Install `mole-research.conf` as
`/etc/systemd/system/mole-api.service.d/zzz-research.conf`, after the calendar
drop-in. Reload systemd and restart FastAPI. The entry point imports
the existing calendar and notes routes, and uses the deployed
`conversation_text.py` formatter for the public summary.

Queries go to the public search provider. Groq receives the query and at
most five short excerpts. The summary describes these excerpts and the
source URLs remain traceable to OpenClaw's search response.
