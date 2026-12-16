"""Client and deterministic routing for public web research."""

import json
import os
import re
from http.client import HTTPException
from typing import Self
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from pydantic import ValidationError

from ..telemetry import active_traceparent
from ..voice import VoiceError
from .contracts import Intent, ResearchAnswer, ResearchError
from .notes import MAX_RESPONSE_BYTES, NoRedirect

SEARCH = re.compile(
    r"^(?:mole[, ]+)?"
    r"(?:busca(?:me)?|búscame|investiga|averigua|consulta en (?:internet|la web))"
    r"(?: (?:en (?:internet|la web)|sobre))?\s+(.+)$",
    re.IGNORECASE,
)


def research_intent(original: str) -> Intent | None:
    if match := SEARCH.fullmatch(original.strip()):
        return Intent("research_web", {"query": match[1].strip()})
    return None


class FastApiResearch:
    def __init__(self, token: str) -> None:
        self._token = token
        self._http = build_opener(ProxyHandler({}), NoRedirect())

    @classmethod
    def from_environment(cls) -> Self:
        token = os.environ.get("MOLE_API_TOKEN", "")
        if not token or not token.isascii() or not token.isalnum():
            raise VoiceError("Falta un token válido de FastAPI.")
        return cls(token)

    def investigate(self, query: str) -> ResearchAnswer:
        request = Request(
            "http://127.0.0.1:18890/investigar",
            data=json.dumps({"consulta": query}, ensure_ascii=False).encode(),
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        if traceparent := active_traceparent():
            request.add_header("Traceparent", traceparent)
        try:
            with self._http.open(request, timeout=50) as response:
                body = response.read(MAX_RESPONSE_BYTES + 1)
            if len(body) > MAX_RESPONSE_BYTES:
                raise ResearchError(
                    "El resultado de la búsqueda supera el tamaño permitido."
                )
            return ResearchAnswer.model_validate_json(body)
        except HTTPError as error:
            error.close()
            message = (
                "La investigación web todavía no está activada en el VPS."
                if error.code == 404
                else "No he podido contrastar la búsqueda con fuentes."
            )
            raise ResearchError(message) from None
        except (OSError, HTTPException, ValidationError):
            raise ResearchError("No puedo consultar la web ahora mismo.") from None
