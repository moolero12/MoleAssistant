"""HTTP adapter for the private FastAPI notes task."""

import os
from http.client import HTTPException
from typing import Self
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import UUID

from pydantic import Field, ValidationError

from ..telemetry import active_traceparent
from ..voice import VoiceError
from .contracts import NotesError, NotesSummary

ENDPOINT = "http://127.0.0.1:18890/peticiones"
MAX_RESPONSE_BYTES = 64 * 1024


class NoRedirect(HTTPRedirectHandler):
    """Prevent forwarding the application token to another URL."""

    max_redirections = 0


class ApiSummary(NotesSummary):
    id: UUID
    resumen: str = Field(min_length=1, max_length=16_000)
    fuentes: list[str] = Field(min_length=1, max_length=10)


class FastApiNotes:
    def __init__(self, token: str) -> None:
        self._token = token
        self._http = build_opener(ProxyHandler({}), NoRedirect())

    @classmethod
    def from_environment(cls) -> Self:
        token = os.environ.get("MOLE_API_TOKEN", "")
        if not token or not token.isascii() or not token.isalnum():
            raise VoiceError(
                "Falta un token válido de FastAPI. Usa scripts/talk-vps.ps1."
            )
        return cls(token)

    def summarize(self) -> NotesSummary:
        # Only the registered task identifier leaves the Windows client.
        request = Request(
            ENDPOINT,
            data=b'{"tarea":"resumir_notas"}',
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        if traceparent := active_traceparent():
            request.add_header("Traceparent", traceparent)
        try:
            with self._http.open(request, timeout=70) as response:
                body = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as error:
            error.close()
            if error.code == 401:
                raise NotesError("El VPS ha rechazado el token de M.O.L.E.") from None
            raise NotesError(
                "El servicio del VPS no ha podido generar el resumen."
            ) from None
        except TimeoutError:
            raise NotesError("El VPS ha tardado demasiado en responder.") from None
        except (URLError, OSError, HTTPException):
            raise NotesError(
                "No puedo conectar con el VPS. Comprueba el túnel SSH."
            ) from None
        if len(body) > MAX_RESPONSE_BYTES:
            raise NotesError("La respuesta del VPS supera el tamaño permitido.")
        try:
            return ApiSummary.model_validate_json(body)
        except ValidationError:
            raise NotesError(
                "El VPS ha devuelto un resumen con un formato inesperado."
            ) from None
