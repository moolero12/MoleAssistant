import json
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock

import pytest
from langsmith import tracing_context
from langsmith.utils import tracing_is_enabled

from mole.commands import engine, windows
from mole.commands.contracts import DesktopError
from mole.commands.engine import CommandEngine, CommandSession
from mole.commands.voice_bridge import voice_responder
from mole.voice import VoiceError


@pytest.mark.parametrize(
    ("text", "method", "args", "clip"),
    [
        (
            "Mole, abre la calculadora, por favor.",
            "open_app",
            ("calculator",),
            "apps.calculator_opened",
        ),
        (
            "Y abre la calculadora.",
            "open_app",
            ("calculator",),
            "apps.calculator_opened",
        ),
        ("Arranca VS Code.", "open_app", ("vscode",), "apps.vscode_opened"),
        ("Abre el CSGO.", "open_app", ("counter_strike",), None),
        ("Ábreme el ce ese go.", "open_app", ("counter_strike",), None),
        ("Lanza el CS2.", "open_app", ("counter_strike",), None),
        ("Abre el Counter.", "open_app", ("counter_strike",), None),
        (
            "Pon en marcha el navegador web.",
            "open_app",
            ("browser",),
            "apps.browser_opened",
        ),
        ("¡Más volumen!", "change_volume", ("up",), "audio.volume_up"),
        ("Reduce el volumen.", "change_volume", ("down",), "audio.volume_down"),
        ("Silencia el ordenador.", "set_mute", (True,), "audio.sound_off"),
        ("Restaura el sonido.", "set_mute", (False,), "audio.sound_on"),
    ],
)
def test_deterministic_commands(
    text: str, method: str, args: tuple[object, ...], clip: str | None
) -> None:
    desktop = Mock()
    session = CommandSession(CommandEngine(desktop))
    result = session.handle(text)
    assert result.status == "ok"
    assert result.clip == clip
    getattr(desktop, method).assert_called_once_with(*args)


@pytest.mark.parametrize(
    "utterance",
    [
        "Abre PowerShell",
        "Abre C:\\Windows\\System32\\cmd.exe",
        "Abre la calculadora y ejecuta otra orden",
        "Abre la calculadora & whoami",
        "Abre el CSGO con argumentos",
        "No subas el volumen",
        "Hola " * 100,
    ],
)
def test_unknown_or_unregistered_input_has_no_effect(utterance: str) -> None:
    desktop = Mock()
    reply = CommandSession(CommandEngine(desktop)).handle(utterance)
    assert reply.status in {"denied", "unknown"}
    assert not desktop.mock_calls


def test_permission_policy_applies_to_text_and_tool_registry() -> None:
    desktop = Mock()
    app = CommandEngine(desktop, allowed=frozenset({"greet"}))
    assert CommandSession(app).handle("Abre el navegador").status == "denied"
    assert CommandSession(app).handle("Abre el CSGO").status == "denied"
    assert [tool.name for tool in app.tools()] == ["greet"]
    desktop.open_app.assert_not_called()


def test_counter_strike_uses_the_fixed_steam_arguments(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    steam = tmp_path / "steam.exe"
    launch = Mock()
    monkeypatch.setattr(windows, "_require_windows", lambda: None)
    monkeypatch.setattr(windows, "_steam_paths", lambda: iter([steam]))
    monkeypatch.setattr(windows.subprocess, "Popen", launch)
    reply = CommandSession(CommandEngine(windows.WindowsDesktop())).handle(
        "Abre el CSGO"
    )
    assert reply.status == "ok"
    launch.assert_called_once_with(
        [str(steam), "-applaunch", "730"], cwd=tmp_path, shell=False
    )


def test_counter_strike_reports_missing_steam(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(windows, "_require_windows", lambda: None)
    monkeypatch.setattr(windows, "_steam_paths", lambda: iter(()))
    reply = CommandSession(CommandEngine(windows.WindowsDesktop())).handle(
        "Abre el CSGO"
    )
    assert reply.status == "error"
    assert "No encuentro Steam" in reply.text


def test_structured_tools_share_validation_and_cannot_approve_shutdown() -> None:
    desktop = Mock()
    app = CommandEngine(desktop)
    tools = {tool.name: tool for tool in app.tools()}
    assert (
        tools["open_app"].invoke({"app": "calculator"})["clip"]
        == "apps.calculator_opened"
    )
    assert (
        tools["open_app"].invoke({"app": "calculator", "path": "cmd.exe"})["status"]
        == "invalid"
    )
    assert tools["set_mute"].invoke({"muted": "false"})["status"] == "invalid"
    assert tools["shutdown"].invoke({"approved": True})["status"] == "invalid"
    assert tools["shutdown"].invoke({})["status"] == "confirm"
    assert not CommandSession(app).handle("sí").close
    desktop.open_app.assert_called_once_with("calculator")
    desktop.set_mute.assert_not_called()


def test_shutdown_approval_is_local_one_shot_and_cancelable() -> None:
    app = CommandEngine(Mock())
    session = CommandSession(app)
    assert session.handle("Cierra el asistente").status == "confirm"
    assert not CommandSession(app).handle("Sí").close
    assert session.handle("Cancela").status == "cancelled"
    assert not session.handle("Sí").close
    assert session.handle("Cierra el asistente").status == "confirm"
    assert session.handle("Sí").close
    assert not session.handle("Sí").close
    assert session.handle("Cierra el asistente").status == "confirm"
    assert session.handle("Descansa").clip == "standby.ready"
    assert not session.handle("Sí").close


def test_expired_confirmation_cannot_close(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(engine, "monotonic", Mock(side_effect=[10.0, 30.0]))
    session = CommandSession(CommandEngine(Mock()))
    assert session.handle("Cierra el asistente").status == "confirm"
    result = session.handle("Sí")
    assert result.clip == "confirmation.expired"
    assert not result.close


def test_desktop_failures_and_volume_bounds() -> None:
    desktop = Mock()
    desktop.open_app.side_effect = DesktopError(
        "Falta la aplicación.", "apps.vscode_missing"
    )
    desktop.change_volume.return_value = False
    session = CommandSession(CommandEngine(desktop))
    assert session.handle("Abre VS Code").status == "error"
    assert session.handle("Sube el volumen").clip == "audio.volume_max"
    assert session.handle("Baja el volumen").clip == "audio.volume_min"


def test_local_effects_disable_ambient_tracing() -> None:
    desktop = Mock()

    def assert_local(*_: object) -> None:
        assert tracing_is_enabled() is False

    desktop.open_app.side_effect = assert_local
    app = CommandEngine(desktop)
    tool = next(item for item in app.tools() if item.name == "open_app")
    with tracing_context(enabled=True):
        assert CommandSession(app).handle("Abre la calculadora").status == "ok"
        assert tool.invoke({"app": "calculator"})["status"] == "ok"


def test_windows_launch_uses_a_fixed_executable_without_shell(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    executable = tmp_path / "msedge.exe"
    launch = Mock()
    monkeypatch.setattr(windows, "_require_windows", lambda: None)
    monkeypatch.setattr(windows, "_app_paths", lambda _: iter([executable]))
    monkeypatch.setattr(windows.subprocess, "Popen", launch)
    windows.WindowsDesktop().open_app("browser")
    launch.assert_called_once_with(
        [str(executable), "about:blank"], cwd=tmp_path, shell=False
    )


def test_reply_clips_are_in_the_project_catalog() -> None:
    catalog = (
        Path(__file__).resolve().parents[1] / "voice-downloader" / "catalog.es-ES.json"
    )
    clips = {
        item["id"] for item in json.loads(catalog.read_text(encoding="utf-8"))["clips"]
    }
    from mole.timers import Timers

    session = CommandSession(CommandEngine(Mock(), timers=Timers()))
    for text in (
        "Hola",
        "Ayuda",
        "Abre la calculadora",
        "Sube el volumen",
        "Quita el sonido",
        "Abre otra app",
        "¿Me oyes?",
        "Descansa",
        "Cierra el asistente",
        "Sí",
    ):
        assert session.handle(text).clip in clips


def test_windows_volume_clamps_and_mutes_explicitly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    endpoint = Mock()
    endpoint.GetMasterVolumeLevelScalar.side_effect = [0.96, 1.0, 0.04]
    monkeypatch.setattr(windows, "_playback_endpoint", lambda: nullcontext(endpoint))
    desktop = windows.WindowsDesktop()
    assert desktop.change_volume("up")
    assert not desktop.change_volume("up")
    assert desktop.change_volume("down")
    desktop.set_mute(True)
    assert [
        call.args for call in endpoint.SetMasterVolumeLevelScalar.call_args_list
    ] == [
        (1.0, None),
        (0.0, None),
    ]
    endpoint.SetMute.assert_called_once_with(True, None)


def test_missing_reply_audio_does_not_retry_the_windows_effect(tmp_path: Path) -> None:
    desktop = Mock()
    session = CommandSession(CommandEngine(desktop))
    respond = voice_responder(session, tmp_path, None)
    reply = respond("Abre la calculadora")
    assert reply.text.startswith("He abierto la calculadora.")
    assert "Audio de respuesta no disponible." in reply.text
    desktop.open_app.assert_called_once_with("calculator")


def test_voice_reply_uses_the_selected_output_and_closes_only_after_confirmation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    wav = tmp_path / "reply.wav"
    loader = Mock(return_value=wav)
    speaker = Mock(side_effect=[None, VoiceError("Sin salida.")])
    monkeypatch.setattr("mole.commands.voice_bridge.bank_asset", loader)
    monkeypatch.setattr("mole.commands.voice_bridge.play_wav", speaker)
    respond = voice_responder(CommandSession(CommandEngine(Mock())), tmp_path, 9)
    assert not respond("Cierra el asistente").close
    loader.assert_called_with(tmp_path, "voice", "shutdown.confirm")
    assert respond("Sí").close
    loader.assert_called_with(tmp_path, "voice", "shutdown.goodbye")
    assert [call.args for call in speaker.call_args_list] == [(wav, 9), (wav, 9)]
