# Privacy and AI transparency

M.O.L.E. is a bootcamp prototype operated by the repository owner. Access is
for the owner and invited evaluators. The Windows window and the Telegram
welcome identify it as an AI assistant. Its generated voice reads the reply
and model output can be inaccurate. Review any proposed calendar change before
confirming it.

## What goes where

| Feature | Data and destination | Purpose |
|---|---|---|
| Desktop wake and recognition | Windows processes microphone audio in memory. | Detect activation and transcribe a command locally. |
| Desktop remote actions | The private VPS receives the request through SSH. Pocket TTS receives the text it reads and returns audio in memory. | Complete a remote action or narrate its reply. |
| Calendar | The VPS uses the owner's Google OAuth authorization. Google receives the selected calendar operation. Complex wording or clarification can go through OpenClaw and Groq. Simple daily reads use fixed date rules. | List events or prepare and apply confirmed changes. |
| Notes and web research | OpenClaw reads the project notes or invokes a dedicated search agent. A search provider receives the query. Groq can receive project notes as a fallback, public result excerpts for summarization or unresolved instructions for classification. | Route a request and generate a response. |
| Telegram | Telegram handles the private chat, sent audio and replies. The VPS processes the paired owner's messages and transcribes downloaded voice notes in memory. | Provide a text and voice-message channel. |
| Observability | Local JSONL, private workstation Langfuse and the VPS quota database store timings, outcomes, counts and identifiers. The optional calendar demo includes an allowlisted question and a count/date projection. | Debug the workflow, audit attempts and demonstrate the route. |

The Windows app keeps conversation history in the open window. Calendar
drafts expire and are kept in process memory until confirmed or discarded.
The VPS keeps only the paired Telegram identifier and update offset in its
local bot state. Telegram chat history and Calendar events follow the
respective account and provider settings. The quota database drops rows
older than its 30-day UTC window on the next provider attempt. Local JSONL and
Langfuse traces persist until the operator removes them. Use a test calendar
or synthetic events during a shared-screen presentation.

## Controls and requests

Pause wake detection from the window or close M.O.L.E. Revoke the Google
Calendar grant in the Google account to disconnect the integration. Ask the
project owner through the agreed bootcamp channel for access, correction or
removal of project-controlled data, or to disconnect the Telegram pairing.
The project owner can remove the scoped local metrics and traces, revoke
tokens and disconnect the corresponding service. Provider-controlled copies
can also be managed through the provider account. Keep backups private and
include them in any retention or deletion procedure.

## Before allowing other users

Document the named controller and contact, purposes and appropriate lawful
bases, provider roles, hosting locations, applicable transfer safeguards,
retention periods and the process for exercising data-subject rights. Check
the current account terms and agreements for each enabled service. The
prototype documentation records the current data flow and safeguards.
Source code is Apache-2.0. Voice models, reference recordings and cue assets
have their own terms and permission records.

References

- [GDPR, especially Articles 5 and 13](https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng/)
- [European Commission guidance on AI transparency](https://digital-strategy.ec.europa.eu/en/faqs/transparency-obligations-under-article-50-ai-act)
- [Audio asset provenance](../assets/audio/README.md)
