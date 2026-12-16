import json
from pathlib import Path
from unittest.mock import Mock

from mole.commands.engine import CommandEngine, CommandSession
from mole.commands.help_text import LOCAL_HELP_CLIP, LOCAL_HELP_TEXT
from mole.telegram_bot import ALLOWED, HELP, NoDesktop
from mole.timers import Timers


def test_desktop_help_lists_installed_capabilities_and_current_examples():
    local = CommandSession(CommandEngine(Mock(), timers=Timers()))
    offline = local.handle("¿Qué puedes hacer?")
    assert "la calculadora" in offline.text
    assert "Cancelar temporizadores" in offline.text
    assert offline.clip == LOCAL_HELP_CLIP
    assert "Google Calendar" not in offline.text
    assert "Buscar en internet" not in offline.text

    online = CommandSession(
        CommandEngine(
            Mock(), timers=Timers(), calendar=Mock(), notes=Mock(), research=Mock()
        )
    ).handle("¿Qué funciones tienes?")
    assert "Crear eventos con confirmación" in online.text
    assert "Cancelar eventos personales" in online.text
    assert "Buscar en internet" in online.text
    assert "Resumir las notas" in online.text
    assert online.speech_text is not None
    assert "puedes responder directamente" in online.speech_text


def test_telegram_help_shows_only_its_remote_capabilities():
    reply = CommandSession(
        CommandEngine(
            NoDesktop(), allowed=ALLOWED, calendar=Mock(), notes=Mock(), research=Mock()
        )
    ).handle("¿En qué me puedes ayudar?")
    for guide in (reply.text, HELP):
        assert "Google Calendar" in guide
        assert "Buscar en internet" in guide
        assert "Resumir las notas" in guide
        assert "temporizadores" not in guide
        assert "calculadora" not in guide
    assert reply.clip is None


def test_offline_help_catalog_matches_the_current_spoken_copy():
    root = Path(__file__).resolve().parents[1]
    catalog = json.loads(
        (root / "voice-downloader/catalog.es-ES.json").read_text(encoding="utf-8")
    )
    assert (
        next(item["text"] for item in catalog["clips"] if item["id"] == LOCAL_HELP_CLIP)
        == LOCAL_HELP_TEXT
    )
