# M.O.L.E.

M.O.L.E. (Modular Orchestrator for Logic and Execution) is a personal voice
assistant for Windows and a private Telegram chat. The desktop recognizes
Spanish speech locally after the wake phrase or push-to-talk. Replies use
the local voice bank or stream in Mole's voice from the VPS. The Telegram
channel accepts text or voice notes and replies in the chat.

For the bootcamp assessment, start with the [technical delivery](docs/DELIVERY.md).
Download the [Neoland final presentation (PowerPoint)](docs/MOLE-Neoland.pptx)
for the architecture, live demo and 12-minute speaker notes.
The [deployment guide](docs/DEPLOYMENT.md) covers the API and Langfuse Compose
stacks. See the [privacy notice](docs/PRIVACY.md) for what each integration
processes and the controls available to the operator.

## Start the app

From the repository root in PowerShell, with uv installed, run:

```powershell
.\mole.ps1
```

The first launch prepares missing dependencies and pinned speech models. When
the window opens, wait for **Micrófono abierto · Di «Oye, Mole»**, then say
«Oye, Mole» on its own. Wait for the cue or listening indicator before speaking
the command. Activation stays available when another window has focus. Use
**Pausar «Oye, Mole»** to stop wake listening, or close the app to stop the
session. The push-to-talk button and Space are available in the window.

Local commands work with the prepared models when the VPS is unavailable.
See the [desktop startup specification](specs/012-default-voice-startup/spec.md).

## Development setup

Run these commands from the repository root in PowerShell. Python 3.12.16
is pinned for project development. The first command makes the interpreter
available to uv without changing the system Python.

```powershell
$env:UV_PYTHON_INSTALL_DIR = Join-Path (Get-Location) '.python'
uvx --python 3.14 --from 'uv==0.13.12' uv python install 3.12.16
uv sync --locked
uv run --locked python --version
```

GitHub Spec Kit v1.4.5 provides the project workflow and the Codex skills in
`.agents/skills/`. See [AGENTS.md](AGENTS.md) for branch policy, workflow,
validation, and contributor instructions.

For new work, use the [issue-to-PR workflow](docs/DELIVERY-WORKFLOW.md) to
prepare a branch from `staging` and open a linked draft pull request.

## Pull request checks

Run the same quality checks locally in the locked environment.

```powershell
uv sync --locked
uv run --locked ruff check mole deploy scripts tests voice-downloader
uv run --locked ruff format --check mole deploy scripts tests voice-downloader
uv run --locked mypy
uv run --locked pytest --cov=mole.commands.engine --cov=mole.commands.intents --cov=mole.evaluate --cov=mole.telemetry --cov=mole.voice --cov=mole.wake --cov=mole.wake_eval --cov=voice-downloader --cov-report=term-missing --cov-fail-under=80
```

GitHub Actions runs quality checks on Windows and Linux, audits the locked
Python dependencies, and scans the Git history with redacted matches. The
route check enforces the promotion policy on PRs when branch protection
requires it. Review these checks before merging, including when GitHub
branch protection is unavailable. See the [CI specification](specs/002-engineering-foundation/spec.md).

## Local audio banks

The [Pocket TTS bank procedure](specs/020-pocket-voice-bank/spec.md)
provisions prerecorded Spanish responses. The
[audio downloader](voice-downloader/README.md) also provisions short interface
cues. The [asset layout](assets/audio/README.md) describes where to place the WAVs
and manifests. The
[audio specification](specs/001-audio-assets/spec.md) records the asset contract.

## Local voice diagnostics

Install the optional voice dependencies and prepare a multilingual model
once. This downloads public model weights into the ignored `models/voice/`
directory. Windows needs Python with Tk for the hold-to-talk window and
the [Microsoft Visual C++ runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist)
if the speech libraries cannot load their DLLs.

```powershell
uv sync --locked --extra voice
uv run --locked --extra voice python -m mole model fetch --model small
uv run --locked --extra voice python -m mole devices
uv run --locked --extra voice python -m mole doctor --model small
uv run --locked --extra voice python -m mole talk
```

In the window, hold the button or Space while you speak and release to
transcribe. The mic closes before recognition. Leaving the window during
capture cancels it. The limit is 15 seconds. The window shows the transcript
and keeps no recording. Add `--input-device <id>` to choose another input.
Add `--cue --output-device <id>` for a capture-end cue on a selected output.

Recording and recognition work offline once installed. To diagnose speech
recognition or playback independently, use an existing local WAV or clip.
Normal voice startup prefers the multilingual `small` CPU INT8 model.
If it cannot be loaded and `base` is already installed, startup uses the
local `base` model. Use `talk --model base` for a diagnostic comparison.

```powershell
uv run --locked --extra voice python -m mole transcribe assets/audio/voice/es-ES/startup/startup.ready.wav
uv run --locked --extra voice python -m mole play sfx listen_end
uv run --locked --extra voice python -m mole play voice startup.ready
```

The [voice engine specification](specs/003-voice-engine/spec.md) tracks
behavior and validation.

## Local commands

Use the voice window with commands enabled, or type commands in the
diagnostic console. The console uses real Windows effects too.

```powershell
uv run --locked --extra voice python -m mole talk --commands
uv run --locked python -m mole.commands
```

Try «Hola, Mole», «Abre la calculadora», «Abre Visual Studio Code»,
«Abre el navegador», «Abre el CSGO», «Sube el volumen», «Silencia el ordenador»,
«Activa el sonido», «Qué puedes hacer» or «Vuelve a la espera».
«Cierra el asistente» asks for confirmation. Say or type «sí» within 20
seconds to close, or «cancela» to discard it.

The browser launcher prefers the registered Windows default among Edge,
Chrome and Firefox, then tries an installed allowlisted browser. The
Counter-Strike command starts the installed Steam game for app ID 730.
The aliases «Abre el CS2» and «Abre el Counter» start the same game.
The volume commands adjust the default Windows playback endpoint by ten
percentage points or set its mute state. Voice replies use the existing
Spanish bank and fall back to text when an asset or output is unavailable.
See the [command specification](specs/004-command-orchestration/spec.md).

## Local timers

You can ask for the same action in different ways. M.O.L.E. first tries
local routing and uses the private VPS to interpret unresolved requests.
For example, «Ponme una cuenta atrás de dos minutos» starts a timer and
«Hazle un hueco al ensayo para mañana» opens a calendar proposal.

When M.O.L.E. asks for a missing detail or confirmation, wait for
**Esperando tu respuesta…** and answer directly. For example, say «Pon un
temporizador» and then «dos minutos». The same rule applies to calendar
titles, event confirmations and selecting which timer to cancel.

Say «Pon un temporizador de diez minutos» or «Pon un temporizador de un minuto
y treinta segundos». **Tareas activas** shows the remaining time and a
**Cancelar** button per timer. Ask «¿Cuánto queda?» or say «Cancela el
temporizador dos». «Cancélalo» works when a single timer is active.

Up to three timers run while the app stays open. At expiry, the app posts a
message and plays the timer clip from the local Pocket TTS bank. If the
microphone or speaker is busy, the reminder audio waits its turn. The panel
shows exact countdowns offline. With VPS speech enabled, Mole can also say
the exact remaining time aloud.

## Google Calendar

Say «¿Qué tengo mañana?» to read your agenda or «Agenda una reunión mañana
a las diez» to prepare an event. Review the title and time before saying
«Sí» to add it to your primary calendar. See the [calendar setup](specs/023-google-calendar/plan.md)
to authorize your Google account.

Say «Cancela la reunión Ensayo de mañana en Google Calendar» to look up an
event. Verify the title and time before confirming its deletion. After Mole
finishes reading a confirmation, say «sí» or «cancela» during the short
listening window. With listening paused, use push-to-talk to answer.

## Telegram

The private Telegram bot accepts text and voice notes and replies in the
same chat. It uses the VPS calendar, web research and project notes.
Follow the [Telegram setup](specs/029-telegram-channel/plan.md) to link it to
your account.

## Web research

Say «Busca en internet qué ha cambiado en FastAPI». M.O.L.E. reads the
summary and shows the public source URLs in the conversation. The
[research deployment](specs/026-web-research/plan.md) describes the
private VPS gateway and its search provider.

## VPS notes from Windows

With the SSH alias `vps-codex` available, the normal launcher connects to the
VPS. Say «Resume las notas del proyecto» after the wake cue or using push-to-talk.
The window shows the Spanish summary, its sources and the route chosen by
FastAPI. It tries OpenClaw and then Groq directly. If both routes fail, it
shows short excerpts from the VPS notes and identifies them as the local
fallback. The conversation window displays the Markdown first. Pocket TTS
on the VPS then streams the
summary in Mole's voice while Windows plays the incoming audio. Replies from
the local bank, including «Hola», also play automatically after the text.
Use **Detener audio** to stop and **Reproducir audio** to hear the reply again.
For notes, M.O.L.E. plays the waiting cue
before fetching the summary.
Use **Pantalla completa** or **F11** to fill the display. Press **Esc**
to return to the window.
See the [desktop style guide](docs/STYLE-GUIDE.md) for colours, type, icons and voice states.
See the [streaming speech specification](specs/019-streaming-speech/spec.md).
Local commands continue to run on Windows.

```powershell
.\scripts\talk-vps.ps1 -Check
.\scripts\talk-vps.ps1 -NoWake
```

`-Check` runs the command using text input for diagnosis. `-NoWake` starts a
manual-only voice session for troubleshooting. The normal launcher
forwards port 18890 over SSH, reads the FastAPI token for the client process
and closes the tunnel on exit. The microphone stays local. One recognized notes
request can use the remote provider budget. See the [VPS notes specification](specs/007-vps-notes/spec.md).

### Langfuse tracing

The launcher sends sanitized turn and provider timings to the configured
Langfuse project by default. On the workstation with the local instance,
sign in at `http://127.0.0.1:13000` and select **Traces**. See the
[local deployment notes](specs/013-local-langfuse/spec.md) for startup,
the private VPS connection, and recovery.

```powershell
.\scripts\talk-vps.ps1 -Check
.\scripts\talk-vps.ps1 -NoObserve
```

Use `-NoObserve` to disable export for the session. Existing `-Observe`
commands still work. If the launcher cannot configure Langfuse, it warns
and saves metrics locally while keeping the FastAPI connection. Direct
Python entry points still use `--langfuse` to enable export.

When a local project is configured, the launcher opens a private SSH reverse
forward so FastAPI can publish to the same project during a Windows session.
An unavailable export leaves local metrics available.

The desktop observation lists durations and results by phase. FastAPI and each
provider attempt appear under the same trace ID, with token counts when
reported. Audio, transcripts, notes and generated summaries stay out of
observability. See the
[default tracing specification](specs/009-default-langfuse/spec.md) and the
[distributed tracing specification](specs/008-langfuse-tracing/spec.md).

## Metrics and local evaluation

Metrics are off by default. Add `--metrics` to the voice or console session to
append timing and outcome records to `.mole/metrics.jsonl`. Each record
contains random IDs, phase names, status codes, elapsed times and a known
model label. No audio, transcript or command arguments are kept.

```powershell
uv run --locked --extra voice python -m mole talk --commands --metrics
uv run --locked python -m mole.commands --metrics "Hola, Mole"
uv run --locked python -m mole.evaluate --repeat 3
```

For optional Langfuse export, set `LANGFUSE_PUBLIC_KEY` and
`LANGFUSE_SECRET_KEY` in the process environment. Set `LANGFUSE_BASE_URL` if
your project uses a region other than the SDK default. Install the
`telemetry` extra and pass `--langfuse`. It also keeps the local JSONL
record, including if the remote sink cannot be used. The SDK exports the
same allowlisted projection through an isolated tracer. Phase latencies
are in the trace metadata.

```powershell
uv run --locked --extra voice --extra telemetry python -m mole talk --commands --langfuse
```

The text evaluation uses simulated Windows actions. For offline acoustic
evaluation, place a JSON manifest in the ignored `.mole/` directory and
provide an audio root. WAV paths are relative to that root, or to the
manifest directory when `--audio-root` is omitted.

```json
{
  "version": 1,
  "cases": [
    {"id": "sample", "wav": "calculator.wav", "expected_text": "Abre la calculadora.", "intent": "open_app"}
  ]
}
```

```powershell
uv run --locked --extra voice python -m mole.evaluate --wav-manifest .mole/audio-eval.json --audio-root .mole/audio --model base
```

The [evaluation specification](specs/005-observability-evaluation/spec.md)
defines the dataset, coverage limits and recorded baselines.

## «Oye, Mole» diagnostics

To prepare wake detection separately, install the wake extra and fetch the pinned
[Vosk Spanish model](https://alphacephei.com/vosk/models). Its Apache-2.0
weights are kept in the ignored `models/wake/` directory.

```powershell
uv sync --locked --extra voice --extra wake
uv run --locked --extra voice --extra wake python -m mole wake fetch
uv run --locked --extra voice --extra wake python -m mole talk --commands --wake
```

The diagnostic command with `--wake` arms detection when the app opens. Say
the phrase on its own, wait for the capture cue or the listening indicator,
and speak the command within five seconds. The detector waits again after the
reply. A mono input between 16 and 96 kHz is required for activation.

The detector waits locally for the complete phrase and discards audio it
hears while armed. To measure it with your own samples, use WAV PCM mono
16-bit files beside a local JSON manifest with positive and negative cases.

```json
{
  "version": 1,
  "cases": [
    {"id": "wake", "wav": "oye-mole.wav", "wake": true},
    {"id": "near-match", "wav": "hola-mole.wav", "wake": false}
  ]
}
```

```powershell
uv run --locked --extra wake python -m mole wake evaluate .mole/wake-eval/manifest.json
```

The [wake phrase specification](specs/006-wake-word/spec.md) describes the
detector and its offline evaluation.

The project's code is licensed under [Apache-2.0](LICENSE). The upstream
Spec Kit scaffolding retains its [MIT license](.specify/LICENSE). Keep generated
audio and provider credentials in local storage and record the terms applicable
to each audio bank.
