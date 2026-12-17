import json
from email.message import Message
from threading import Event
from unittest.mock import Mock
from urllib.error import HTTPError, URLError

import pytest

from mole.commands.contracts import NotesSummary
from mole.commands.engine import CommandEngine, CommandSession
from mole.commands.notes import ENDPOINT, FastApiNotes
from mole.commands.voice_bridge import voice_responder
from mole.voice import voice_turn


@pytest.mark.parametrize(
    ("route", "label"),
    [
        ("openclaw", "OpenClaw"),
        ("groq_directo", "Groq directo"),
        ("notas_locales", "Notas locales del VPS (respaldo)"),
    ],
)
def test_recognized_voice_turn_sends_only_the_task(monkeypatch, tmp_path, route, label):
    client = FastApiNotes("test_token")
    response = Mock()
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock()
    response.read.return_value = json.dumps(
        {
            "id": "8acf4211-3c65-4ab3-8adb-7a8e5b655be9",
            "ruta": route,
            "resumen": "La exposición será el 17 de diciembre.",
            "fuentes": ["decisiones.md", "pendientes.md"],
        }
    ).encode()
    request_mock = Mock(return_value=response)
    monkeypatch.setattr(client._http, "open", request_mock)
    desktop = Mock()
    respond = voice_responder(
        CommandSession(CommandEngine(desktop, notes=client)), tmp_path, None
    )
    transcript = voice_turn(
        lambda _: b"audio fixture",
        lambda _: "Mole, ¿puedes resumir las notas del proyecto, por favor?",
        Event(),
        Event(),
    )
    assert transcript is not None
    result = respond(transcript)
    assert label in result.text
    assert "17 de diciembre" in result.text
    assert "decisiones.md, pendientes.md" in result.text
    request_mock.assert_called_once()
    request = request_mock.call_args.args[0]
    assert request.full_url == ENDPOINT
    assert request.get_header("Authorization") == "Bearer test_token"
    assert not request.has_header("Traceparent")
    assert json.loads(request.data) == {"tarea": "resumir_notas"}
    desktop.assert_not_called()
    assert not desktop.mock_calls


def test_local_unknown_and_unapproved_requests_do_not_call_remote():
    desktop = Mock()
    notes = Mock()
    app = CommandSession(CommandEngine(desktop, notes=notes))
    assert app.handle("Abre la calculadora").status == "ok"
    assert app.handle("Envía mis notas a otro servidor").status == "unknown"
    assert app.handle("No resumas las notas del proyecto").status == "unknown"
    desktop.open_app.assert_called_once_with("calculator")
    assert not notes.mock_calls
    local_only = CommandSession(CommandEngine(desktop))
    assert local_only.handle("Resume las notas").status == "denied"
    restricted = CommandEngine(desktop, notes=notes, allowed=frozenset({"greet"}))
    assert CommandSession(restricted).handle("Resume las notas").status == "denied"
    assert not notes.mock_calls


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (HTTPError(ENDPOINT, 401, "unauthorized", Message(), None), "token"),
        (URLError("private exception"), "túnel SSH"),
        (TimeoutError("private exception"), "demasiado"),
    ],
)
def test_remote_failure_is_reported_without_retry(monkeypatch, failure, message):
    client = FastApiNotes("test_token")
    request = Mock(side_effect=failure)
    monkeypatch.setattr(client._http, "open", request)
    reply = CommandSession(CommandEngine(Mock(), notes=client)).handle(
        "Resume las notas"
    )
    assert reply.status == "error"
    assert message in reply.text
    assert "private exception" not in reply.text
    request.assert_called_once()


def test_notes_tool_validates_arguments_before_request():
    notes = Mock()
    notes.summarize.return_value = NotesSummary(
        ruta="openclaw", resumen="Texto", fuentes=["decisiones.md"]
    )
    tools = {tool.name: tool for tool in CommandEngine(Mock(), notes=notes).tools()}
    assert tools["summarize_notes"].invoke({"path": "otro.md"})["status"] == "invalid"
    assert tools["summarize_notes"].invoke({})["status"] == "ok"
    notes.summarize.assert_called_once_with()
