import json
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta, timezone
from email.message import Message
from unittest.mock import Mock, call
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pytest

from deploy.calendar_service import (
    CalendarFailure,
    CalendarService,
    CancelEvent,
    CancelTarget,
    Credentials,
    DraftExpired,
    GoogleCalendar,
    Listing,
    NewEvent,
    daily_listing,
)
from mole.commands.calendar import FastApiCalendar
from mole.commands.calendar_intents import calendar_intent
from mole.commands.contracts import CalendarAnswer, ClarificationAnswer
from mole.commands.engine import CommandEngine, CommandSession
from mole.commands.intents import normalize
from mole.telemetry import LangfuseSink, Recorder, TraceRecord


def model_output(decision: dict) -> dict:
    return {
        "status": "completed",
        "output": [
            {"content": [{"type": "output_text", "text": json.dumps(decision)}]},
        ],
    }


@pytest.mark.parametrize(
    ("demo", "kind", "question", "expected"),
    [
        (True, "voice", "¿Qué tengo mañana?", True),
        (False, "voice", "¿Qué tengo mañana?", False),
        (True, "telegram", "¿Qué tengo mañana?", False),
        (True, "voice", "¿Qué tengo mañana con Persona Privada?", False),
        (True, "voice", "¿Qué tengo mañana? Evento único", False),
    ],
)
def test_calendar_demo_projects_only_a_daily_read(
    monkeypatch, demo, kind, question, expected
) -> None:
    calendar = FastApiCalendar("unused")
    answer = CalendarAnswer(
        text=(
            "Agenda del 17/12/2026.\n\n- 09:30 · Título privado\n"
            "- 16:00 · Datos privados\nHay más eventos en ese periodo."
        )
    )
    monkeypatch.setattr(calendar, "_post", Mock(return_value=answer))
    client = Mock()
    sdk = Mock()
    sdk.propagate_attributes.return_value = nullcontext()
    records: list[TraceRecord] = []
    sink = LangfuseSink(sdk, client, calendar_demo=demo)
    with Recorder(records.append, langfuse=sink, kind=kind).turn():
        assert calendar.prepare(question, create=False, answers=[]) == answer
    root = client.start_observation.return_value
    if expected:
        root.start_observation.assert_called_once_with(
            name="mole.calendar.demo_exchange", input=question
        )
        projection = root.start_observation.return_value.update.call_args.kwargs
        assert projection["output"] == {
            "fecha": "17/12/2026",
            "eventos_mostrados": 2,
            "hay_mas_eventos": True,
        }
    else:
        root.start_observation.assert_not_called()
    assert "privad" not in str(client.mock_calls).lower()
    assert question not in json.dumps(records, ensure_ascii=False)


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
        service.prepare("¿Qué tengo esta semana?", False)
    google.insert.assert_not_called()
    google.list.assert_not_called()


@pytest.mark.parametrize("provider_error", [True, False])
def test_calendar_read_uses_backup_when_openclaw_fails_or_returns_the_wrong_action(
    provider_error: bool,
) -> None:
    event = event_decision()
    google = Mock()
    google.list.return_value = "Agenda de prueba."
    primary = (
        Mock(side_effect=CalendarFailure("OpenClaw is unavailable"))
        if provider_error
        else Mock(return_value=model_output(event))
    )
    list_decision = {key: event[key] for key in ("start", "end")} | {"kind": "list"}
    backup = Mock(return_value=model_output(list_decision))
    service = CalendarService(google, primary, UTC, fallback=backup)
    assert service.prepare("¿Qué tengo esta semana?", False) == {
        "text": "Agenda de prueba.",
        "draft": None,
    }
    backup.assert_called_once_with(primary.call_args.args[0])
    google.list.assert_called_once()
    google.insert.assert_not_called()
    google.delete.assert_not_called()


@pytest.mark.parametrize(
    ("text", "day"),
    [
        ("¿Qué tengo mañana?", 29),
        ("Mírame la agenda de mañana en Google Calendar", 29),
        ("¿Qué tengo programado en mi calendario mañana?", 29),
        ("Mañana, ¿qué tengo?", 29),
        ("Dime qué tengo hoy", 28),
        ("¿Qué citas tengo pasado mañana?", 30),
    ],
)
def test_daily_agenda_uses_midnight_boundaries_in_the_calendar_zone(
    text: str, day: int
):
    madrid = timezone(timedelta(hours=1))
    now = datetime(2026, 3, 28, 19, 30, tzinfo=madrid)
    window = daily_listing(text, now)
    assert window is not None
    assert window.start == datetime(2026, 3, day, tzinfo=madrid)
    assert window.end == datetime(2026, 3, day + 1, tzinfo=madrid)


def test_daily_agenda_uses_both_local_midnights_on_the_dst_change():
    try:
        madrid = ZoneInfo("Europe/Madrid")
    except ZoneInfoNotFoundError:
        pytest.skip("System timezone database is unavailable on this host")
    window = daily_listing(
        "¿Qué tengo mañana?", datetime(2026, 3, 28, 19, 30, tzinfo=madrid)
    )
    assert window is not None
    assert window.start == datetime(2026, 3, 29, tzinfo=madrid)
    assert window.end == datetime(2026, 3, 30, tzinfo=madrid)
    assert window.end.astimezone(UTC) - window.start.astimezone(UTC) == timedelta(
        hours=23
    )


@pytest.mark.parametrize(
    "text",
    [
        "¿Qué tengo de mañana al viernes?",
        "¿Qué tengo mañana por la tarde?",
        "¿Qué tengo esta semana?",
    ],
)
def test_daily_shortcut_does_not_override_a_more_specific_range(text: str):
    assert daily_listing(text, datetime.now(UTC)) is None


def test_tomorrows_agenda_bypasses_both_models():
    google, primary, backup = Mock(), Mock(), Mock()
    google.list.return_value = "Agenda de mañana."
    service = CalendarService(google, primary, UTC, fallback=backup)
    assert service.prepare("¿Qué tengo mañana?", False)["text"] == "Agenda de mañana."
    primary.assert_not_called()
    backup.assert_not_called()
    bounds = google.list.call_args.args[1]
    assert bounds.end - bounds.start == timedelta(days=1)


def test_day_first_agenda_routes_without_mistaking_an_unrelated_topic():
    text = "Mañana, ¿qué tengo en mi calendario?"
    result = calendar_intent(normalize(text), text)
    assert result is not None and result.name == "list_calendar_events"
    text = "Mañana, ¿qué hay de noticias?"
    assert calendar_intent(normalize(text), text) is None


def test_backup_can_only_prepare_an_event_pending_confirmation() -> None:
    google = Mock()
    primary = Mock(return_value={"status": "incomplete"})
    backup = Mock(return_value=model_output(event_decision()))
    service = CalendarService(google, primary, UTC, fallback=backup)
    assert service.prepare("Agenda Ensayo mañana", True)["draft"]
    google.insert.assert_not_called()


def test_calendar_skips_backup_when_openclaw_answers():
    google = Mock()
    primary = Mock(
        return_value=model_output({"kind": "clarify", "question": "¿Qué título?"})
    )
    backup = Mock()
    service = CalendarService(google, primary, UTC, fallback=backup)
    assert service.prepare("Agenda un evento mañana", True)["clarify"] is True
    backup.assert_not_called()


def test_session_keeps_local_commands_and_requires_confirmation_for_calendar():
    presenter = Mock()
    identifier = "a" * 32
    presenter.prepare.return_value = CalendarAnswer(
        text="Ensayo mañana a las diez.", draft=identifier
    )
    presenter.confirm.return_value = "He guardado el evento."
    desktop = Mock()
    engine = CommandEngine(desktop, calendar=presenter)
    session = CommandSession(engine)

    assert session.handle("Abre la calculadora").status == "ok"
    desktop.open_app.assert_called_once_with("calculator")
    presenter.prepare.assert_not_called()
    assert session.handle("Crea un evento para mañana: Ensayo.").status == "confirm"
    presenter.prepare.assert_called_once_with(
        "Crea un evento para mañana: Ensayo.", create=True, answers=[]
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
    presenter.prepare.return_value = CalendarAnswer(text="Tienes un ensayo mañana.")
    engine = CommandEngine(Mock(), calendar=presenter)
    session = CommandSession(engine)
    assert session.handle("¿Qué tengo mañana?").text == "Tienes un ensayo mañana."
    assert presenter.prepare.call_args == call(
        "¿Qué tengo mañana?", create=False, answers=[]
    )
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


def test_cancellation_consumes_the_exact_preview_only_once():
    decision = event_decision()
    decision["kind"] = "cancel"
    target = CancelTarget(
        "ensayo123", '"version-1"', "Ensayo", "17/12/2026 a las 10:00"
    )
    google = Mock()
    google.find_cancellation.return_value = ("", target)
    service = CalendarService(google, Mock(return_value=model_output(decision)), UTC)
    result = service.prepare_cancel("Cancela el evento Ensayo de mañana")
    assert "Ensayo" in str(result["text"])
    assert target.start in str(result["text"])
    draft = result["draft"]
    assert draft is not None
    google.delete.assert_not_called()
    assert "He borrado" in str(service.confirm(draft)["text"])
    google.delete.assert_called_once_with(google.credentials.return_value, target)
    with pytest.raises(DraftExpired):
        service.confirm(draft)


def test_model_cannot_supply_a_title_not_spoken_by_the_user():
    decision = event_decision() | {"kind": "cancel", "title": "Otro"}
    google = Mock()
    service = CalendarService(google, Mock(return_value=model_output(decision)), UTC)
    assert service.prepare_cancel("Cancela Ensayo mañana")["draft"] is None
    google.find_cancellation.assert_not_called()


def test_expired_cancellation_never_writes(monkeypatch):
    decision = event_decision() | {"kind": "cancel"}
    google = Mock()
    google.find_cancellation.return_value = (
        "",
        CancelTarget("ensayo123", '"version-1"', "Ensayo", "Mañana"),
    )
    service = CalendarService(google, Mock(return_value=model_output(decision)), UTC)
    monkeypatch.setattr("deploy.calendar_service.monotonic", lambda: 10.0)
    result = service.prepare_cancel("Cancela Ensayo mañana")
    draft = result["draft"]
    assert draft is not None
    monkeypatch.setattr("deploy.calendar_service.monotonic", lambda: 130.0)
    with pytest.raises(DraftExpired):
        service.confirm(draft)
    google.delete.assert_not_called()


@pytest.mark.parametrize("answer", ["Cancela", "", "Abre la calculadora"])
def test_automatic_confirmation_dismisses_without_executing_unrelated_speech(answer):
    calendar = Mock()
    calendar.prepare_cancel.return_value = CalendarAnswer(
        text="Ensayo mañana a las diez.", draft="a" * 32
    )
    desktop = Mock()
    session = CommandSession(CommandEngine(desktop, calendar=calendar))
    assert session.handle("Cancela el evento Ensayo de mañana").status == "confirm"
    assert session.handle(answer, confirmation_only=True).status == "cancelled"
    assert session.handle("Sí").status == "cancelled"
    calendar.confirm.assert_not_called()
    desktop.open_app.assert_not_called()


def test_spoken_yes_uses_the_pending_calendar_draft():
    calendar = Mock()
    draft = "a" * 32
    calendar.prepare_cancel.return_value = CalendarAnswer(
        text="Ensayo mañana a las diez.", draft=draft
    )
    calendar.confirm.return_value = "He borrado Ensayo."
    session = CommandSession(CommandEngine(Mock(), calendar=calendar))
    assert session.handle("Borra la cita Ensayo de mañana").status == "confirm"
    assert session.handle("Sí", confirmation_only=True).text == "He borrado Ensayo."
    calendar.confirm.assert_called_once_with(draft)


def test_calendar_clarification_keeps_date_and_only_confirms_after_preview():
    calendar = Mock()
    draft = "a" * 32
    title_question = "¿Qué título quieres ponerle al evento?"
    calendar.prepare.side_effect = [
        CalendarAnswer(text=title_question, clarify=True),
        CalendarAnswer(text="Ensayo mañana a las diez.", draft=draft),
    ]
    session = CommandSession(CommandEngine(Mock(), calendar=calendar))
    original = "Agenda un evento mañana a las diez"
    assert session.handle(original).status == "clarify"
    assert session.handle("Ensayo", confirmation_only=True).status == "confirm"
    calendar.prepare.assert_called_with(
        original,
        create=True,
        answers=[ClarificationAnswer(question=title_question, answer="Ensayo")],
    )
    calendar.confirm.assert_not_called()
    session.handle("Sí", confirmation_only=True)
    calendar.confirm.assert_called_once_with(draft)


def test_server_asks_for_missing_title_and_combines_the_original_request_with_the_reply():
    decide = Mock(
        side_effect=[
            model_output(event_decision() | {"title": "Evento"}),
            model_output(event_decision()),
        ]
    )
    google = Mock()
    service = CalendarService(google, decide, UTC)
    original = "Agenda un evento mañana a las diez"
    prompt = service.prepare(original, True)
    assert prompt["clarify"] is True
    assert prompt["draft"] is None
    answer = {"question": str(prompt["text"]), "answer": "Ensayo"}
    assert service.prepare(original, True, [answer])["draft"]
    model_input = json.loads(decide.call_args.args[0]["input"])
    assert model_input["texto"] == original
    assert model_input["aclaraciones"] == [answer]
    google.insert.assert_not_called()


@pytest.mark.parametrize(
    ("extra", "duplicate", "paginated", "eligible"),
    [
        ({}, False, False, True),
        ({}, True, False, False),
        ({}, False, True, False),
        ({"recurringEventId": "serie"}, False, False, False),
        ({"attendees": [{"self": False}]}, False, False, False),
        ({"organizer": {"self": False}}, False, False, False),
    ],
)
def test_cancellation_search_rejects_ambiguous_or_shared_events(
    tmp_path, monkeypatch, extra, duplicate, paginated, eligible
):
    bounds = CancelEvent.model_validate(event_decision() | {"kind": "cancel"})
    event = {
        "id": "ensayo123",
        "etag": '"version-1"',
        "summary": "Ensáyo de la demo",
        "start": {"dateTime": bounds.start.isoformat()},
        "organizer": {"self": True},
        "eventType": "default",
    } | extra
    items = [event, event | {"id": "ensayo456"}] if duplicate else [event]
    listing = {"items": items, "nextPageToken": "more" if paginated else None}
    transport = Mock(side_effect=[{"access_token": "fixture"}, listing])
    monkeypatch.setattr("deploy.calendar_service.request_json", transport)
    google = GoogleCalendar(tmp_path / "secret.json", UTC)
    credentials = Credentials(
        client_id="fixture", client_secret="fixture", refresh_token="fixture"
    )
    _, target = google.find_cancellation(credentials, bounds)
    assert (target is not None) is eligible
    assert transport.call_args.args[0].get_method() == "GET"


@pytest.mark.parametrize("status", [204, 412])
def test_google_deletes_only_the_previewed_version(monkeypatch, tmp_path, status):
    opener = Mock()
    if status == 204:
        opener.open.return_value = Mock(
            __enter__=Mock(return_value=Mock(status=204)),
            __exit__=Mock(return_value=False),
        )
    else:
        opener.open.side_effect = HTTPError(
            "https://example.test", status, "", Message(), None
        )
    monkeypatch.setattr(
        "deploy.calendar_service.build_opener", Mock(return_value=opener)
    )
    monkeypatch.setattr(
        "deploy.calendar_service.request_json",
        Mock(return_value={"access_token": "fixture"}),
    )
    google = GoogleCalendar(tmp_path / "secret.json", UTC)
    credentials = Credentials(
        client_id="fixture", client_secret="fixture", refresh_token="fixture"
    )
    target = CancelTarget("ensayo123", '"version-1"', "Ensayo", "Mañana")
    if status == 204:
        google.delete(credentials, target)
    else:
        with pytest.raises(DraftExpired):
            google.delete(credentials, target)
    request = opener.open.call_args.args[0]
    assert request.get_method() == "DELETE"
    assert request.get_header("If-match") == target.etag
    assert request.full_url.endswith(
        "/calendars/primary/events/ensayo123?sendUpdates=none"
    )
