from pathlib import Path
from threading import Event
from unittest.mock import Mock, call

import pytest

from mole.chat_markdown import markdown_runs
from mole.commands.contracts import Reply
from mole.commands.voice_bridge import present_reply
from mole.voice import VoiceError


def test_fullscreen_keyboard_and_button_share_the_same_state() -> None:
    window = pytest.importorskip("mole.chat_window")
    view = window.ChatWindow.__new__(window.ChatWindow)
    view._root = Mock()
    view._fullscreen = False
    view._scale = 1.0
    view._icons = {}
    view.fullscreen_button = Mock()
    view.transcript = Mock()

    assert view._restore_key(Mock()) is None
    view.toggle_fullscreen()
    view._root.attributes.assert_called_with("-fullscreen", True)
    view.transcript.configure.assert_called_with(font=("Segoe UI", 16), spacing3=5)
    view.fullscreen_button.configure.assert_called_with(
        text="Salir de pantalla completa"
    )
    assert view._restore_key(Mock()) == "break"
    view._root.attributes.assert_called_with("-fullscreen", False)
    view.fullscreen_button.configure.assert_called_with(text="Pantalla completa")
    assert view._fullscreen_key(Mock()) == "break"
    assert view._fullscreen


def test_markdown_preserves_structure_without_executing_html() -> None:
    runs = list(
        markdown_runs(
            "## Resumen\n\n- **Primero**\n- `Después`\n\n"
            "| Día | Evento |\n|---|---|\n| Jueves | Demo |\n\n"
            "<script>alert(1)</script> [Fuente](https://example.test)"
        )
    )
    by_text = {run.text: run.styles for run in runs}
    assert "heading" in by_text["Resumen"]
    assert "strong" in by_text["Primero"]
    assert "code" in by_text["Después"]
    assert "table" in by_text["Demo"]
    assert "link" in by_text["Fuente"]
    assert "https://example.test" not in by_text
    assert "<script>alert(1)</script>" in "".join(run.text for run in runs)


def test_deferred_reply_delivers_text_before_playback(tmp_path, monkeypatch) -> None:
    actions = Mock()
    actions.speech.return_value = b"pcm"
    monkeypatch.setattr(
        "mole.commands.voice_bridge.bank_asset", lambda *args: Path(args[-1])
    )
    monkeypatch.setattr("mole.commands.voice_bridge.play_wav", actions.clip)
    monkeypatch.setattr("mole.commands.voice_bridge.play_wav_bytes", actions.wav)

    reply = present_reply(
        Reply("**Resumen**", None, speech_text="Contenido"),
        tmp_path,
        3,
        actions.speech,
        actions.report,
        announced=True,
        defer_playback=True,
    )

    assert actions.mock_calls == [call.report("**Resumen**"), call.speech("Contenido")]
    assert reply.stream is not None
    stop = Event()
    reply.stream(stop, actions.ready)
    actions.wav.assert_called_once_with(b"pcm", 3, stop=stop, ready=actions.ready)


def test_deferred_reply_keeps_rendered_text_when_synthesis_fails(tmp_path) -> None:
    reply = present_reply(
        Reply("**Resumen**", None),
        tmp_path,
        None,
        Mock(side_effect=VoiceError("Timeout")),
        announced=True,
        defer_playback=True,
    )
    assert reply.text == "**Resumen**"
    assert reply.stream is None
