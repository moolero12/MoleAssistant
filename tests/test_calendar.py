import json
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock, call
from urllib.parse import parse_qs, urlsplit

import pytest

from deploy.calendar_service import (
    CalendarFailure,
    CalendarService,
    Credentials,
    DraftExpired,
    GoogleCalendar,
    Listing,
    NewEvent,
)
from mole.commands.engine import CommandEngine, CommandSession


def model_output(decision: dict) -> dict:
    return {
        "status": "completed",
        "output": [
            {"content": [{"type": "output_text", "text": json.dumps(decision)}]},
        ],
    }


def event_decision() -> dict:
    start = datetime.now(UTC) + timedelta(days=1)
    return {
        "kind": "create",
        "title": "Ensayo",
        "start": start.isoformat(),
        "end": (start + timedelta(minutes=30)).isoformat(),
    }


def test_calendar_draft_is_immutable_single_use_and_only_written_after_confirmation():
    google = Mock()
    decide = Mock(return_value=model_output(event_decision()))
    service = CalendarService(google, decide, UTC)
    result = service.prepare("Crea un evento de ensayo mañana", True)
    identifier = result["draft"]
    assert isinstance(identifier, str) and len(identifier) == 32
    assert "Ensayo" in (result["text"] or "")
    assert decide.call_args.args[0]["model"] == "openclaw/calendar"
    google.insert.assert_not_called()
    service.confirm(identifier)
    google.insert.assert_called_once()
    assert google.insert.call_args.args[1].title == "Ensayo"
    assert google.insert.call_args.args[2] == identifier
    with pytest.raises(DraftExpired):
        service.confirm(identifier)


def test_openclaw_cannot_turn_a_calendar_read_into_a_write():
    google = Mock()
    decide = Mock(return_value=model_output(event_decision()))
    service = CalendarService(google, decide, UTC)
    with pytest.raises(CalendarFailure):
        service.prepare("¿Qué tengo mañana?", False)
    google.insert.assert_not_called()
    google.list.assert_not_called()


def test_session_keeps_local_commands_and_requires_confirmation_for_calendar():
    presenter = Mock()
    identifier = "a" * 32
    presenter.prepare.return_value = ("Ensayo mañana a las diez.", identifier)
    presenter.confirm.return_value = "He guardado el evento."
    desktop = Mock()
    engine = CommandEngine(desktop, calendar=presenter)
    session = CommandSession(engine)

    assert session.handle("Abre la calculadora").status == "ok"
    desktop.open_app.assert_called_once_with("calculator")
    presenter.prepare.assert_not_called()
    assert session.handle("Crea un evento para mañana: Ensayo.").status == "confirm"
    presenter.prepare.assert_called_once_with(
        "Crea un evento para mañana: Ensayo.", create=True
    )
    presenter.confirm.assert_not_called()
    session.handle("Cancela")
    session.handle("Sí")
    presenter.confirm.assert_not_called()
    session.handle("Crea un evento para mañana: Ensayo.")
    result = session.handle("Sí")
    assert result.text == "He guardado el evento."
    presenter.confirm.assert_called_once_with(identifier)
    session.handle("Sí")
    presenter.confirm.assert_called_once()


def test_calendar_agenda_and_direct_tool_cannot_apply_draft():
    presenter = Mock()
    presenter.prepare.return_value = ("Tienes un ensayo mañana.", None)
    engine = CommandEngine(Mock(), calendar=presenter)
    session = CommandSession(engine)
    assert session.handle("¿Qué tengo mañana?").text == "Tienes un ensayo mañana."
    assert presenter.prepare.call_args == call("¿Qué tengo mañana?", create=False)
    direct = next(
        tool for tool in engine.tools() if tool.name == "confirm_calendar_event"
    )
    denied = direct.invoke({"draft": "1" * 32})
    assert denied["status"] == "denied"
    presenter.confirm.assert_not_called()


def test_google_calendar_uses_fixed_primary_calendar_and_no_invite_payload(
    tmp_path, monkeypatch
):
    identifier = "a" * 32
    transport = Mock(
        side_effect=[
            {"access_token": "fixture"},
            {"items": [{"summary": "Ensayo", "start": {"date": "2026-12-17"}}]},
            {"access_token": "fixture"},
            {"id": identifier},
        ]
    )
    monkeypatch.setattr("deploy.calendar_service.request_json", transport)
    google = GoogleCalendar(tmp_path / "secret.json", UTC)
    credentials = Credentials(
        client_id="fixture", client_secret="fixture", refresh_token="fixture"
    )
    event = NewEvent.model_validate(event_decision())
    bounds = Listing(kind="list", start=event.start, end=event.end)

    assert "Todo el día · Ensayo" in google.list(credentials, bounds)
    google.insert(credentials, event, identifier)

    refresh, read, _, write = [item.args[0] for item in transport.call_args_list]
    assert urlsplit(refresh.full_url).hostname == "oauth2.googleapis.com"
    assert "refresh_token" in parse_qs(refresh.data.decode())
    assert urlsplit(read.full_url).path.endswith("/calendars/primary/events")
    assert parse_qs(urlsplit(read.full_url).query)["singleEvents"] == ["true"]
    assert parse_qs(urlsplit(write.full_url).query)["sendUpdates"] == ["none"]
    payload = json.loads(write.data)
    assert payload["id"] == identifier
    assert "attendees" not in payload
