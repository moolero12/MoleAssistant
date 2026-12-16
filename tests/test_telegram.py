import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from mole.commands.contracts import CalendarAnswer, Reply
from mole.commands.engine import CommandEngine, CommandSession
from mole.telegram_api import Telegram, TelegramError
from mole.telegram_bot import ALLOWED, Bot, NoDesktop, Peer, State, chunks
from mole.telemetry import Recorder, TraceRecord

NOW = 10_000


def update(
    number: int, *, peer: int = 123, kind: str = "private", stamp: int = NOW, **content
) -> dict:
    return {
        "update_id": number,
        "message": {
            "chat": {"id": peer, "type": kind},
            "from": {"id": peer, "is_bot": False},
            "date": stamp,
            **content,
        },
    }


def test_pairing_is_private_single_use_and_rejects_old_messages(tmp_path: Path) -> None:
    state = State(tmp_path)
    code = state.new_code(NOW)
    assert code not in (tmp_path / "pair.json").read_text()
    api, handle = Mock(), Mock(return_value=Reply("Hola.", None))
    bot = Bot(api, state, handle, Mock(), lambda: NOW)
    bot.process(update(1, kind="group", text=f"/start {code}"))
    bot.process(update(2, peer=99, text="/start incorrecto"))
    bot.process(update(3, stamp=NOW - 181, text=f"/start {code}"))
    assert state.owner is None
    bot.process(update(4, text=f"/start {code}"))
    bot.process(update(5, peer=99, text=f"/start {code}"))
    bot.process(update(6, peer=99, text="Sí"))
    bot.process(update(7, kind="group", voice={"file_id": "untrusted", "duration": 3}))
    assert state.owner == Peer(123, 123)
    assert State(tmp_path).owner == state.owner
    assert not (tmp_path / "pair.json").exists()
    api.send.assert_called_once()
    api.voice.assert_not_called()
    handle.assert_not_called()


def test_text_and_voice_share_calendar_context_and_replayed_yes_cannot_write_again(
    tmp_path: Path,
) -> None:
    state = State(tmp_path)
    code = state.new_code(NOW)
    assert state.pair(Peer(123, 123), code, NOW)
    calendar = Mock()
    question = "¿Qué título quieres?"
    calendar.prepare.side_effect = [
        CalendarAnswer(text=question, clarify=True),
        CalendarAnswer(text="Ensayo mañana a las diez.", draft="a" * 32),
    ]
    calendar.confirm.return_value = "He guardado el evento."
    api = Mock()
    api.voice.return_value = b"OggSfixture"
    session = CommandSession(
        CommandEngine(NoDesktop(), allowed=ALLOWED, calendar=calendar)
    )
    primary = Mock(return_value="Ensayo")
    approval = Mock(return_value="Sí")
    bot = Bot(
        api,
        state,
        session.handle,
        primary,
        lambda: NOW,
        transcribe_approval=approval,
        expects_confirmation=session.expects_confirmation,
    )
    voice = {"file_id": "test-id", "duration": 4}
    original = "Agenda un evento mañana a las diez"
    bot.process(update(10, text=original))
    bot.process(update(11, voice=voice))
    assert calendar.prepare.call_args.args[0] == original
    assert calendar.prepare.call_args.kwargs["answers"][0].answer == "Ensayo"
    calendar.confirm.assert_not_called()
    assert "Responde «sí»" in api.send.call_args.args[1]
    bot.process(update(12, voice=voice))
    bot.process(update(12, voice=voice))
    Bot(api, State(tmp_path), session.handle, primary, lambda: NOW).process(
        update(12, text="Sí")
    )
    calendar.confirm.assert_called_once_with("a" * 32)
    primary.assert_called_once_with(b"OggSfixture")
    approval.assert_called_once_with(b"OggSfixture")


def test_voice_limits_and_windows_actions(tmp_path: Path) -> None:
    state = State(tmp_path)
    assert state.pair(Peer(123, 123), state.new_code(NOW), NOW)
    api = Mock()
    session = CommandSession(CommandEngine(NoDesktop(), allowed=ALLOWED))
    bot = Bot(api, state, session.handle, Mock(), lambda: NOW)
    bot.process(update(1, voice={"duration": 31, "file_id": "x"}))
    assert "treinta segundos" in api.send.call_args.args[1]
    api.voice.assert_not_called()
    bot.process(update(2, text="Abre la calculadora"))
    assert "no está disponible en Telegram" in api.send.call_args.args[1]


def test_only_owner_messages_get_a_sanitized_telegram_trace(tmp_path: Path) -> None:
    state = State(tmp_path)
    assert state.pair(Peer(123, 123), state.new_code(NOW), NOW)
    api = Mock()
    api.voice.return_value = b"OggS-private-audio"
    records: list[TraceRecord] = []
    session = CommandSession(CommandEngine(NoDesktop(), allowed=ALLOWED))
    bot = Bot(
        api,
        state,
        session.handle,
        Mock(return_value="hola"),
        lambda: NOW,
        recorder=Recorder(records.append, kind="telegram"),
    )
    voice = {"duration": 3, "file_id": "private-file"}
    bot.process(update(1, peer=99, voice=voice))
    assert not records
    bot.process(update(2, voice=voice))
    (record,) = records
    assert record["kind"] == "telegram"
    assert [item["phase"] for item in record["phases"]][:2] == [
        "capture",
        "transcription",
    ]
    assert record["phases"][-1]["phase"] == "delivery"
    assert "private" not in json.dumps(record)


def test_download_stays_on_telegram_and_rejects_path_traversal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = Telegram("123456:" + "a" * 32)
    monkeypatch.setattr(
        client, "_call", Mock(return_value={"file_path": "voice/../private"})
    )
    read = Mock()
    monkeypatch.setattr(client, "_read", read)
    with pytest.raises(TelegramError):
        client.voice("id")
    read.assert_not_called()


def test_answer_chunks_keep_emoji_below_telegram_limit() -> None:
    text = "🎙" * 4200
    parts = list(chunks(text))
    assert "".join(parts) == text
    assert all(len(part.encode("utf-16-le")) // 2 <= 4096 for part in parts)
