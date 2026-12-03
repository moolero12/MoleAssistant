# M.O.L.E.

M.O.L.E. (Modular Orchestrator for Logic and Execution) is a personal voice
assistant for Windows. The first release is designed to listen on demand,
recognize Spanish commands locally, run an authorized action, and play a
prerecorded Spanish response.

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

## Pull request checks

Run the same quality checks locally in the locked environment.

```powershell
uv sync --locked
uv run --locked ruff check mole scripts tests voice-downloader
uv run --locked ruff format --check mole scripts tests voice-downloader
uv run --locked mypy
uv run --locked pytest --cov=mole.commands.engine --cov=mole.commands.intents --cov=mole.voice --cov=voice-downloader --cov-report=term-missing --cov-fail-under=80
```

GitHub Actions runs quality checks on Windows and Linux, audits the locked
Python dependencies, and scans the Git history with redacted matches. The
route check enforces the promotion policy on PRs when branch protection
requires it. Review these checks before merging, including when GitHub
branch protection is unavailable. See the [CI specification](specs/002-engineering-foundation/spec.md).

## Local audio banks

The [audio downloader](voice-downloader/README.md) provisions prerecorded
Spanish responses and short interface cues. The [asset layout](assets/audio/README.md)
describes where to place the WAVs and manifests. The
[audio specification](specs/001-audio-assets/spec.md) records the asset contract.

## Local voice engine

Install the optional voice dependencies and prepare a multilingual model
once. This downloads public model weights into the ignored `models/voice/`
directory. Windows needs Python with Tk for the hold-to-talk window and
the [Microsoft Visual C++ runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist)
if the speech libraries cannot load their DLLs.

```powershell
uv sync --locked --extra voice
uv run --locked --extra voice python -m mole model fetch --model base
uv run --locked --extra voice python -m mole devices
uv run --locked --extra voice python -m mole doctor
uv run --locked --extra voice python -m mole talk
```

In the window, hold the button or Space while you speak and release to
transcribe. The mic closes before recognition. Leaving the window during
capture cancels it. The limit is 15 seconds. The window shows the transcript
and keeps no recording. Add `--input-device <id>` to choose another input.
Add `--cue --output-device <id>` for a capture-end cue on a selected output.

Recording and recognition work offline once installed. To diagnose speech
recognition or playback independently, use an existing local WAV or clip.
Fetch `small` and add `--model small` to try the other CPU INT8 model.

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
«Abre el navegador», «Sube el volumen», «Silencia el ordenador»,
«Activa el sonido», «Qué puedes hacer» or «Vuelve a la espera».
«Cierra el asistente» asks for confirmation. Say or type «sí» within 20
seconds to close, or «cancela» to discard it.

The browser launcher prefers the registered Windows default among Edge,
Chrome and Firefox, then tries an installed allowlisted browser. The
volume commands adjust the default Windows playback endpoint by ten
percentage points or set its mute state. Voice replies use the existing
Spanish bank and fall back to text when an asset or output is unavailable.
See the [command specification](specs/004-command-orchestration/spec.md).

The project's code is licensed under [Apache-2.0](LICENSE). The upstream
Spec Kit scaffolding retains its [MIT license](.specify/LICENSE). Keep generated
audio and provider credentials in local storage and record the terms applicable
to each audio bank.
