# Neoland technical delivery

M.O.L.E. is a Windows voice assistant with a private Telegram channel and a
FastAPI service on a Linux VPS. Use the commit selected by the repository
owner for the assessment. The repository is private and the evaluator
needs access to the selected GitHub ref.

| Requirement | Evidence |
|---|---|
| Issue, branch and linked pull request | [Delivery workflow](DELIVERY-WORKFLOW.md), [delivery issue](https://github.com/moolero12/MoleAssistant/issues/83) and [CI](../.github/workflows/ci.yml) |
| Repository, user data and AI transparency | [README](../README.md), [license](../LICENSE), [privacy notice](PRIVACY.md), [security policy](../SECURITY.md) and [contributing](../CONTRIBUTING.md) |
| Desktop frontend | [Style guide](STYLE-GUIDE.md) and [Windows startup](../README.md#start-the-app) |
| Project metrics | [Aggregate usage report](#aggregate-usage-report) and [Langfuse traces](LANGFUSE-DEMO.md) |
| Automated tests | [Test commands](../README.md#pull-request-checks), [quota tests](../tests/test_usage_budget.py) and [research tests](../tests/test_research.py) |
| AI safeguards | [Controls and verification](#controls-and-verification) |
| Reproducible containers | [Deployment guide](DEPLOYMENT.md), [FastAPI Compose](../compose.api.yaml) and [Langfuse Compose](../deploy/langfuse/compose.yaml) |

## Aggregate usage report

Read the current UTC day's provider usage at the protected FastAPI endpoint
`GET /metricas/ia`. On the systemd deployment, an operator can render a
terminal table without retrieving the API token.

```powershell
$usage = ssh vps-codex 'cd /opt/mole-api && runuser -u mole-api -- .venv-observability/bin/python -m usage_budget' | ConvertFrom-Json
$usage.utc_date
$usage.providers | Format-Table provider,daily_limit,attempts,blocked,failures,unresolved,reported_tokens,mean_latency_ms
```

An allowed attempt spends one call before the request goes out. An unresolved
attempt stays counted when the network or process exits before reporting an
outcome. `reported_tokens` sums provider-reported counts and is null when
there were no token reports. A single OpenClaw gateway call can contain
multiple internal steps. This report is an application quota and aggregate
HTTP telemetry. Use the provider console to verify billing and provider-wide
quotas. Results start when the ledger is installed.

Langfuse complements the day totals with per-request trees. Open the private
project's **Dashboards** for aggregate views and **Tracing** to expand timings,
model attempts and backups. For the demo, keep the same time range for both
views. A simple daily calendar query reaches Google without spending a Groq
or OpenClaw model call.

## Controls and verification

| Control | How to demonstrate it |
|---|---|
| Authorization and sensitive changes | Show a calendar preview and cancel it. The model proposes typed details and the application verifies the allowed action before writing. |
| External data | Show the local research regression with an instruction in a search result. It remains data and a model response that proposes an action fails validation. |
| Tool isolation | The notes gateway has workspace-only read permission. The separate search gateway can only invoke `web_search`. |
| Per-call cost and latency | Known commands route locally, provider payloads have limits and timeouts, and calendar and notes have at most one backup route per task. |
| Cumulative usage | Default caps are 60 direct Groq calls, 40 OpenClaw gateway calls and 30 web tool calls per UTC day. The SQLite ledger makes reservations atomic across workers. An unavailable ledger prevents provider calls. Use an isolated container with a cap of zero to see blocked calls without spending credits. |
| Privacy | Show a regular sanitized trace or the dedicated calendar demo projection. Use the [privacy notice](PRIVACY.md) to explain provider routing and data control. |

Before handing over, run the checks on the final ref, verify the evaluator
can open it, and rehearse mic, voice and tool availability on the demo PC.
