# Google Calendar deployment and authorization

The VPS adds `deploy/calendar_entry.py` and `deploy/calendar_service.py` to
`/opt/mole-api`. Install `deploy/mole-calendar.conf` as
`/etc/systemd/system/mole-api.service.d/zz-calendar.conf`, then reload systemd
and restart `mole-api`. The entry point imports the existing FastAPI app.
It reads the calendar credentials from `/etc/mole-calendar/google.json`.

On the VPS gateway, provision the `calendar` agent with
`agents.ownership = "explicit"`. Set both
`agents.defaults.authInheritance.agentId` and
`agents.defaults.systemAgent.agentId` to `main`. Explicit ownership also
requires the notes request in `/opt/mole-api/app.py` to select `openclaw/main`.
Set `agents.entries.main.workspace` to the existing read-only `/opt/mole-demo`
mount so the main agent can still read `decisiones.md` and `pendientes.md`.
Set the calendar workspace to the empty directory
`/home/node/.openclaw/workspace-calendar`. Keep `tools.fs.workspaceOnly` enabled
and allow only `read` for the calendar agent. Keep that workspace free of
personal data, credentials and links to other directories. An explicit tool
allowlist that resolves to zero tools stops the request before inference.
Validate the candidate with the installed OpenClaw version before applying it.
The application calls it as `openclaw/calendar`.

If OpenClaw times out or returns no usable decision, FastAPI attempts one
direct Groq request using `openai/gpt-oss-120b`. Both decisions go through
the same bounds, title and confirmation checks. This fallback only
interprets the request; Google credentials and event writes remain in the
calendar service.

## Authorize a Google account

1. In a Google Cloud project, enable the Calendar API. In Google Auth
   Platform, configure the consent screen and create an OAuth client of type
   **Desktop app**. If the audience is external and the app is in testing,
   add the Google account that owns the calendar as a test user.
2. Save the downloaded OAuth client JSON locally as
   `.mole/google-calendar-client.json`. From the repository directory, run:

   ```powershell
   uv run --locked python scripts/authorize_google_calendar.py --client .mole/google-calendar-client.json --output .mole/google-calendar-authorized.json
   ```

3. Sign in and grant access in the browser. The helper uses a loopback
   callback and requests offline access for events on calendars owned by
   this account.

Copy the authorized file privately using the existing SSH alias. Install it
with owner `root`, group `mole-api` and mode `0640` under the protected
`/etc/mole-calendar` directory. Keep both JSON files out of Git and logs.
The service reads the file on the next calendar request.

With the normal launcher, try «¿Qué tengo mañana?». For a write smoke
test, preview a specific event and approve it only when directed by the
account owner. External OAuth apps in Testing generally receive refresh
tokens that expire after seven days for Calendar scopes.

References
- [Google Cloud Calendar API setup](https://developers.google.com/workspace/calendar/api/quickstart/python)
- [Google desktop authorization](https://developers.google.com/identity/protocols/oauth2/native-app)
- [Calendar scopes](https://developers.google.com/workspace/calendar/api/auth)
- [OpenClaw OpenResponses](https://docs.openclaw.ai/gateway/openresponses-http-api)
