"""Private Google Calendar transport for voice commands."""

import json
import os
import re
from http.client import HTTPException
from typing import Self
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from pydantic import ValidationError

from ..telemetry import active_traceparent, calendar_demo_exchange
from ..voice import VoiceError
from .contracts import CalendarAnswer, CalendarError, ClarificationAnswer
from .notes import NoRedirect

ENDPOINT = "http://127.0.0.1:18890/calendario"
MAX_BODY = 64 * 1024
DEMO_QUESTION = re.compile(
    r"¿?qu[eé] (?:eventos )?tengo (?:hoy|(?:pasado )?ma[ñn]ana)[?.]?",
    re.IGNORECASE,
)
AGENDA_DAY = re.compile(r"Agenda del (\d{2}/\d{2}/\d{4})\.")


def _demo_result(answer: CalendarAnswer) -> dict[str, str | int | bool]:
    # Export the date and count from the real response without event details.
    if answer.clarify:
        return {"resultado": "aclaración"}
    if answer.draft is None and (day := AGENDA_DAY.match(answer.text)) is not None:
        lines = answer.text.splitlines()
        return {
            "fecha": day[1],
            "eventos_mostrados": sum(line.startswith("- ") for line in lines[1:]),
            "hay_mas_eventos": "Hay más eventos en ese periodo." in lines[1:],
        }
    return {"resultado": "respuesta recibida"}


class FastApiCalendar:
    def __init__(self, token: str) -> None:
        self._token = token
        self._http = build_opener(ProxyHandler({}), NoRedirect())

    @classmethod
    def from_environment(cls) -> Self:
        token = os.environ.get("MOLE_API_TOKEN", "")
        if not token or not token.isascii() or not token.isalnum():
            raise VoiceError("Falta un token válido de FastAPI.")
        return cls(token)

    def prepare(
        self, text: str, *, create: bool, answers: list[ClarificationAnswer]
    ) -> CalendarAnswer:
        body = {
            "texto": text,
            "crear": create,
            "respuestas": [item.model_dump() for item in answers],
        }
        question = text.strip()
        if create or answers or DEMO_QUESTION.fullmatch(question) is None:
            return self._post("/preparar", body)
        with calendar_demo_exchange(question) as show_result:
            answer = self._post("/preparar", body)
            if show_result is not None:
                show_result(_demo_result(answer))
            return answer

    def prepare_cancel(
        self, text: str, *, answers: list[ClarificationAnswer]
    ) -> CalendarAnswer:
        return self._post(
            "/cancelar/preparar",
            {
                "texto": text,
                "respuestas": [item.model_dump() for item in answers],
            },
        )

    def confirm(self, draft: str) -> str:
        return self._post("/confirmar", {"borrador": draft}).text

    def _post(self, path: str, body: dict[str, object]) -> CalendarAnswer:
        request = Request(
            ENDPOINT + path,
            data=json.dumps(body, ensure_ascii=False).encode(),
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        if traceparent := active_traceparent():
            request.add_header("Traceparent", traceparent)
        try:
            with self._http.open(request, timeout=65) as response:
                data = response.read(MAX_BODY + 1)
            if len(data) > MAX_BODY:
                raise CalendarError("La respuesta del calendario es demasiado larga.")
            return CalendarAnswer.model_validate_json(data)
        except HTTPError as error:
            error.close()
            message = {
                404: "Google Calendar todavía no está activado en el VPS.",
                409: "La solicitud ha caducado o el evento ha cambiado. Comprueba tu agenda.",
                503: "Google Calendar todavía no está conectado o no está disponible.",
            }.get(error.code, "No se pudo completar la petición de Google Calendar.")
            if path == "/confirmar" and error.code in {500, 502, 504}:
                message = (
                    "No puedo asegurar si se aplicó el cambio. Comprueba tu agenda."
                )
            raise CalendarError(message) from None
        except (URLError, OSError, HTTPException, ValidationError):
            if path == "/confirmar":
                raise CalendarError(
                    "No puedo asegurar si se aplicó el cambio. Comprueba tu agenda."
                ) from None
            raise CalendarError(
                "No puedo consultar el calendario ahora mismo."
            ) from None
