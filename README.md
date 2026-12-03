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

The project's code is licensed under [Apache-2.0](LICENSE). The upstream
Spec Kit scaffolding retains its [MIT license](.specify/LICENSE). Keep generated
audio and provider credentials in local storage and record the terms applicable
to each audio bank.
