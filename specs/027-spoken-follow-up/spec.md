# Spoken follow-up for every capability

When a capability needs a missing value or explicit confirmation, it must
return a typed follow-up. The desktop asks for the answer and opens input
after audio output closes. The user can answer directly without the wake
phrase. Input ends after speech followed by a pause, or after fifteen seconds
at most. Paused voice activation still allows a manual push-to-talk reply.

An answer to a clarification is supplied only to the pending action. The
session retains its question and prior answers. Cancellation, timeout or
three unsuccessful clarification rounds discard it. Calendar writes still
require an additional affirmative confirmation after the preview.

Creating an event without a title asks for the title and retains its date
and time. Disambiguating a calendar deletion retains the original event
request. Creating a timer without a duration asks for one. If several timers
are active, an ambiguous cancellation asks for the timer number.
