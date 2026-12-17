from unittest.mock import Mock

import pytest

from mole.commands.contracts import CalendarAnswer
from mole.commands.engine import CommandEngine, CommandSession
from mole.commands.intents import normalize
from mole.commands.interpretation import Classification, interpret
from mole.timers import Timers


@pytest.mark.parametrize(
    ("text", "intent"),
    [
        ("¿Me puedes abrir la calculadora?", "open_app"),
        ("Súbeme el volumen", "change_volume"),
        ("Ponlo en silencio", "set_mute"),
        ("Quédate a la espera", "standby"),
        ("Cierra la app", "shutdown"),
        ("Ponme al día con las notas del proyecto", "summarize_notes"),
        ("Ponme una cuenta atrás de dos minutos", "start_timer"),
        ("¿Cuánto le queda al temporizador número dos?", "list_timers"),
        ("Ponme un evento a las cinco y media", "prepare_calendar_event"),
        ("Mírame la agenda de mañana", "list_calendar_events"),
        ("Bórrame la cita del calendario de mañana", "prepare_calendar_cancellation"),
        ("Busca en internet las novedades de FastAPI", "research_web"),
    ],
)
def test_common_variants_stay_local(text: str, intent: str) -> None:
    classifier = Mock()
    engine = CommandEngine(Mock(), classifier=classifier, timers=Timers())
    selection = engine.select_intent(text, normalize(text))
    assert selection is not None and selection.name == intent
    classifier.classify.assert_not_called()


def test_classifier_keeps_original_calendar_details_and_confirmation() -> None:
    calendar = Mock()
    calendar.prepare.return_value = CalendarAnswer(
        text="Ensayo mañana.", draft="a" * 32
    )
    classifier = Mock()
    classifier.classify.return_value = Classification(
        action="prepare_calendar_event", fragment="otra fecha"
    )
    session = CommandSession(
        CommandEngine(Mock(), calendar=calendar, classifier=classifier)
    )
    text = "Hazle un hueco al ensayo para mañana a media tarde"
    assert session.handle(text).status == "confirm"
    calendar.prepare.assert_called_once_with(text, create=True, answers=[])
    calendar.confirm.assert_not_called()
    session.handle("Sí, confirmo")
    calendar.confirm.assert_called_once_with("a" * 32)
    classifier.classify.assert_called_once()


def test_fallback_cannot_add_an_unspoken_timer_duration() -> None:
    classifier = Mock()
    classifier.classify.return_value = Classification(
        action="start_timer", fragment="dos horas"
    )
    timers = Timers()
    session = CommandSession(
        CommandEngine(Mock(), timers=timers, classifier=classifier)
    )
    assert session.handle("Haz que empiece una cuenta atrás").status == "clarify"
    assert not timers.active()
    assert session.handle("cinco minutos", confirmation_only=True).status == "ok"


def test_fallback_accepts_a_duration_with_the_original_request_verb() -> None:
    classifier = Mock()
    classifier.classify.return_value = Classification(
        action="start_timer", fragment="cuenta cuarenta y cinco segundos"
    )
    timers = Timers(lambda: 0.0)
    session = CommandSession(
        CommandEngine(Mock(), timers=timers, classifier=classifier)
    )
    assert session.handle("Cuenta cuarenta y cinco segundos hacia atrás").status == "ok"
    assert timers.active() == ((1, 45),)


@pytest.mark.parametrize(
    "text", ["Dime si va a llover mañana", "Cancela el recordatorio de mañana"]
)
def test_using_a_date_does_not_make_an_unrelated_command_a_calendar_operation(
    text: str,
) -> None:
    engine = CommandEngine(Mock())
    assert engine.select_intent(text, normalize(text)) is None


def test_rejects_unavailable_or_fabricated_classifications() -> None:
    classifier = Mock()
    classifier.classify.return_value = Classification(
        action="open_calculator", fragment=""
    )
    phrase = "Necesito hacer cuentas"
    assert interpret(classifier, phrase, normalize(phrase), {"research_web"}) is None
    classifier.classify.assert_called_once_with(phrase, ("research_web",))
    assert interpret(classifier, "No abras nada", "no abras nada", {"open_app"}) is None
    classifier.classify.assert_called_once()
    classifier.classify.return_value = Classification(
        action="confirm_calendar_event", fragment="sí"
    )
    assert (
        interpret(
            classifier,
            phrase,
            normalize(phrase),
            {"confirm_calendar_event", "open_app"},
        )
        is None
    )
