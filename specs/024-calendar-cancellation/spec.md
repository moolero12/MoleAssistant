# Calendar cancellation and spoken confirmation

M.O.L.E. accepts requests such as «Cancela la reunión Ensayo de mañana en
Google Calendar». OpenClaw extracts the title and requested time window.
FastAPI searches the primary calendar and offers to delete a single matching
personal event. The preview states its title, date and time or all-day status.

If there is no match, several matches, or the search would be incomplete,
the user gets a clarification without an actionable draft. Recurring and
shared events stay outside this feature. A confirmed draft can delete only the
event ID and version shown. Cancellation, expiry, a changed event, or reuse
of a draft cannot delete an event.

When the app asks for confirmation, it opens a single five-second listen
after the audio output closes. An accepted answer confirms or cancels that
pending action. Silence and unrelated speech dismiss the pending action.
Pausing listening leaves push-to-talk available for a manual reply.
