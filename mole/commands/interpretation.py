"""Adapt semantic classifications to the same typed actions as local commands."""

import json
import os
import re
from collections.abc import Collection
from http.client import HTTPException
from typing import Protocol
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from pydantic import Field, ValidationError

from ..telemetry import active_traceparent
from ..voice import VoiceError
from .contracts import Arguments, Intent
from .intents import normalize
from .notes import NoRedirect
from .timer_intents import duration_seconds, number_value

VARIANTS = {
    "open_browser": Intent("open_app", {"app": "browser"}),
    "open_calculator": Intent("open_app", {"app": "calculator"}),
    "open_vscode": Intent("open_app", {"app": "vscode"}),
    "volume_up": Intent("change_volume", {"direction": "up"}),
    "volume_down": Intent("change_volume", {"direction": "down"}),
    "mute": Intent("set_mute", {"muted": True}),
    "unmute": Intent("set_mute", {"muted": False}),
}
WITH_TEXT = frozenset(
    {"list_calendar_events", "prepare_calendar_event", "prepare_calendar_cancellation"}
)
WITH_TIMER = frozenset({"start_timer", "list_timers", "cancel_timer"})
SIMPLE = frozenset({"greet", "help", "standby", "shutdown", "summarize_notes"})
ROUTES = {key: value.name for key, value in VARIANTS.items()} | {
    key: key for key in WITH_TEXT | WITH_TIMER | SIMPLE | {"research_web"}
}
NEGATED = re.compile(r"^(?:no|nunca|ni|en ningun caso) (?!se que\b)")
DURATION_LEAD = re.compile(r"^(?:cuenta|durante|de|para) ")
DURATION_END = re.compile(r" (?:hacia atras|de cuenta atras)$")


class Classification(Arguments):
    action: str = Field(max_length=45)
    fragment: str = Field(max_length=256)


class Classifier(Protocol):
    def classify(
        self, text: str, options: tuple[str, ...]
    ) -> Classification | None: ...


def interpret(
    classifier: Classifier, text: str, normalized: str, allowed: Collection[str]
) -> Intent | None:
    if not normalized or NEGATED.match(normalized):
        return None
    options = tuple(sorted(key for key, action in ROUTES.items() if action in allowed))
    if not options:
        return None
    choice = classifier.classify(text.strip(), options)
    if choice is None or choice.action not in options:
        return None
    action = choice.action
    if action in VARIANTS:
        return VARIANTS[action]
    fragment = normalize(choice.fragment)
    # Keep only fragments supported by the actual utterance. The model cannot invent quantities.
    grounded = bool(fragment and f" {fragment} " in f" {normalized} ")
    if action in WITH_TEXT:
        return Intent(action, {"text": text.strip()})
    if action == "research_web":
        return Intent(
            action, {"query": choice.fragment.strip() if grounded else text.strip()}
        )
    if action == "start_timer":
        words = DURATION_END.sub("", DURATION_LEAD.sub("", fragment))
        if " menos " in f" {normalized} ":
            return None
        return Intent(action, {"seconds": duration_seconds(words) if grounded else 0})
    if action in {"list_timers", "cancel_timer"}:
        if not choice.fragment:
            return Intent(action)
        if not grounded:
            return None
        return Intent(action, {"number": number_value(fragment)})
    return Intent(action)


class FastApiClassifier:
    def __init__(self, token: str) -> None:
        self._token = token
        self._http = build_opener(ProxyHandler({}), NoRedirect())

    @classmethod
    def from_environment(cls) -> "FastApiClassifier":
        token = os.environ.get("MOLE_API_TOKEN", "")
        if not token or not token.isascii() or not token.isalnum():
            raise VoiceError("Falta un token válido de FastAPI.")
        return cls(token)

    def classify(self, text: str, options: tuple[str, ...]) -> Classification | None:
        request = Request(
            "http://127.0.0.1:18890/interpretar",
            data=json.dumps(
                {"texto": text, "opciones": options}, ensure_ascii=False
            ).encode(),
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        if traceparent := active_traceparent():
            request.add_header("Traceparent", traceparent)
        try:
            with self._http.open(request, timeout=14) as response:
                body = response.read(4097)
            return (
                Classification.model_validate_json(body) if len(body) <= 4096 else None
            )
        except HTTPError as error:
            error.close()
        except (OSError, HTTPException, ValidationError):
            pass
        return None
