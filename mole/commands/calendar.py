"""Private Google Calendar transport for voice commands."""

import json
import os
from http.client import HTTPException
from typing import Self
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from pydantic import ValidationError

from ..telemetry import active_traceparent
from ..voice import VoiceError
from .contracts import CalendarAnswer, CalendarError, ClarificationAnswer
from .notes import NoRedirect

ENDPOINT = "http://127.0.0.1:18890/calendario"
MAX_BODY = 64 * 1024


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
        return self._post(
            "/preparar",
            {
                "texto": text,
                "crear": create,
                "respuestas": [item.model_dump() for item in answers],
            },
        )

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
