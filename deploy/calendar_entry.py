"""Add calendar routes to the existing private M.O.L.E. API."""

from pathlib import Path
from zoneinfo import ZoneInfo

from app import (
    OPENCLAW_URL,
    ProviderError,
    app,
    credential,
    provider_json,
    require_token,
)
from calendar_service import (
    ZONE_NAME,
    CalendarFailure,
    CalendarService,
    DraftExpired,
    GoogleCalendar,
)
from fastapi import Depends, HTTPException, Request
from mole_api_observability import observe_provider, observe_request
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool


class CalendarText(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    texto: str = Field(min_length=1, max_length=256)


class PrepareRequest(CalendarText):
    crear: bool


class ConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    borrador: str = Field(pattern=r"^[a-f0-9]{32}$")


async def bounded_json(request: Request) -> bytes:
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 4096:
            raise HTTPException(413, "Solicitud demasiado larga.")
        body.extend(chunk)
    return bytes(body)


@observe_provider("openclaw")
def interpret(payload: dict) -> dict:
    try:
        return provider_json(
            OPENCLAW_URL,
            credential("openclaw-env").split("=", 1)[1],
            payload,
            timeout=35,
        )
    except (ProviderError, OSError, IndexError):
        raise CalendarFailure("OpenClaw is unavailable") from None


zone = ZoneInfo(ZONE_NAME)
service = CalendarService(
    GoogleCalendar(Path("/etc/mole-calendar/google.json"), zone), interpret, zone
)


@app.post("/calendario/preparar", dependencies=[Depends(require_token)])
async def prepare(request: Request) -> dict[str, str | None]:
    try:
        args = PrepareRequest.model_validate_json(await bounded_json(request))
    except ValidationError:
        raise HTTPException(422, "Petición de calendario inválida.") from None
    try:
        with observe_request(request.headers.get("traceparent")):
            return await run_in_threadpool(service.prepare, args.texto, args.crear)
    except CalendarFailure:
        raise HTTPException(503, "El calendario no está disponible.") from None


@app.post("/calendario/cancelar/preparar", dependencies=[Depends(require_token)])
async def prepare_cancel(request: Request) -> dict[str, str | None]:
    try:
        args = CalendarText.model_validate_json(await bounded_json(request))
    except ValidationError:
        raise HTTPException(422, "Petición de calendario inválida.") from None
    try:
        with observe_request(request.headers.get("traceparent")):
            return await run_in_threadpool(service.prepare_cancel, args.texto)
    except CalendarFailure:
        raise HTTPException(503, "El calendario no está disponible.") from None


@app.post("/calendario/confirmar", dependencies=[Depends(require_token)])
async def confirm(request: Request) -> dict[str, str | None]:
    try:
        args = ConfirmRequest.model_validate_json(await bounded_json(request))
    except ValidationError:
        raise HTTPException(422, "Confirmación de calendario inválida.") from None
    try:
        with observe_request(request.headers.get("traceparent")):
            return await run_in_threadpool(service.confirm, args.borrador)
    except DraftExpired:
        raise HTTPException(409, "La propuesta ya no está disponible.") from None
    except CalendarFailure:
        raise HTTPException(
            502, "Comprueba la agenda antes de volver a intentarlo."
        ) from None
