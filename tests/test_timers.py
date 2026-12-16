"""Timer command and countdown regression coverage."""

from unittest.mock import Mock

import pytest

from mole.commands.engine import CommandEngine, CommandSession
from mole.commands.intents import normalize
from mole.commands.timer_intents import duration_seconds
from mole.timers import Timers, countdown


@pytest.mark.parametrize(
    ("text", "seconds"),
    [
        ("diez minutos", 600),
        ("veintidos segundos", 22),
        ("treinta y dos segundos", 32),
        ("una hora y dos minutos y cinco segundos", 3725),
        ("un minuto y medio", 90),
        ("media hora", 1800),
        ("2 minutos 30 segundos", 150),
        ("3 segundos y 2 segundos", 0),
        ("2 minutos y aumenta el volumen", 0),
    ],
)
def test_timer_duration(text: str, seconds: int) -> None:
    assert duration_seconds(text) == seconds


@pytest.mark.parametrize(
    ("text", "seconds"),
    [
        ("1,5 horas", 5400),
        ("2.5 minutos", 150),
        ("1 h 30 min", 5400),
        ("dos coma cero cinco minutos", 123),
        ("1.000 segundos", 1000),
        ("una hora y cuarto", 4500),
        ("-2 minutos", 0),
        ("0,5 segundos", 0),
    ],
)
def test_dictated_numbers_keep_the_exact_duration(text: str, seconds: int) -> None:
    assert duration_seconds(normalize(text)) == seconds


def test_timers_start_query_cancel_and_expire_once() -> None:
    clock = Mock(return_value=100.0)
    timers = Timers(clock)
    desktop = Mock()
    session = CommandSession(CommandEngine(desktop, timers=timers))

    assert (
        session.handle("Pon un temporizador de diez segundos").clip == "timer.started"
    )
    assert session.handle("Pon un temporizador de un minuto").clip == "timer.started"
    clock.return_value = 103.4
    remaining = session.handle("¿Cuánto queda?")
    assert remaining.speech_text is not None
    assert "7 segundos" in remaining.text
    assert "57 segundos" in remaining.text
    assert session.handle("Cancélalo").clip == "timer.choose"
    assert session.handle("Cancela el temporizador dos").status == "ok"
    assert session.handle("¿Cuánto queda en el temporizador 2?").clip == "timer.missing"

    clock.return_value = 110.0
    assert session.handle("¿Cuánto queda?").clip == "timer.empty"
    assert not timers.cancel(1)
    assert timers.poll() == ((), (1,))
    assert timers.poll() == ((), ())
    assert not desktop.mock_calls


def test_timer_questions_listen_for_duration_and_selection() -> None:
    timers = Timers(lambda: 100.0)
    session = CommandSession(CommandEngine(Mock(), timers=timers))
    assert session.handle("Pon un temporizador").status == "clarify"
    assert session.handle("un minuto y medio", confirmation_only=True).status == "ok"
    assert timers.active() == ((1, 90),)
    session.handle("Pon un temporizador de dos minutos")
    assert session.handle("Cancela el temporizador").status == "clarify"
    assert session.handle("el segundo", confirmation_only=True).status == "clarify"
    assert session.handle("el dos", confirmation_only=True).status == "ok"
    assert timers.active() == ((1, 90),)


def test_timer_validation_limits_and_confirmation_routing() -> None:
    timers = Timers(lambda: 100.0)
    session = CommandSession(CommandEngine(Mock(), timers=timers))
    assert (
        session.handle("Pon un temporizador de veinticinco horas").clip
        == "timer.invalid"
    )
    assert session.handle("Pon un temporizador").clip == "timer.invalid"
    for _ in range(3):
        assert session.handle("Pon un temporizador de 1 minuto").status == "ok"
    assert session.handle("Pon un temporizador de 1 minuto").clip == "timer.limit"
    assert session.handle("Cierra la aplicación").status == "confirm"
    assert session.handle("Cancela").clip == "cancellation.cancelled"
    assert len(timers.active()) == 3
    assert countdown(3725) == "01:02:05"
    assert countdown(65) == "01:05"
