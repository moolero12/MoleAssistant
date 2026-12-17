"""Add calendar routes to the existing private M.O.L.E. API."""

import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

from app import (
    GROQ_URL,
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
    CalendarResult,
    CalendarService,
    DraftExpired,
    GoogleCalendar,
)
from fastapi import Depends, HTTPException, Request
from mole_api_observability import (
    observe_provider,
    observe_request,
    observe_tool,
    record_usage,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool


class Exchange(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    question: str = Field(min_length=1, max_length=240)
    answer: str = Field(min_length=1, max_length=256)


class CalendarText(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    texto: str = Field(min_length=1, max_length=256)
    respuestas: list[Exchange] | None = Field(default=None, max_length=3)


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
        result = provider_json(
            OPENCLAW_URL,
            credential("openclaw-env").split("=", 1)[1],
            payload,
            timeout=8,
        )
        record_usage(result.get("usage"))
        if result.get("status") != "completed":
            raise CalendarFailure("OpenClaw did not finish")
        return result
    except (ProviderError, OSError, IndexError):
        raise CalendarFailure("OpenClaw is unavailable") from None


BACKUP_MODEL = "openai/gpt-oss-120b"
DECISION_FIELDS = {
    "list": ("start", "end"),
    "create": ("title", "start", "end"),
    "cancel": ("title", "start", "end"),
    "clarify": ("question",),
}


@observe_provider("groq_directo", model=BACKUP_MODEL)
def interpret_backup(payload: dict) -> dict:
    schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "kind": {"type": "string", "enum": list(DECISION_FIELDS)},
            **{
                name: {"type": "string"}
                for name in ("start", "end", "title", "question")
            },
        },
        "required": ["kind", "start", "end", "title", "question"],
    }
    try:
        result = provider_json(
            GROQ_URL,
            credential("groq-env").split("=", 1)[1],
            {
                "model": BACKUP_MODEL,
                "reasoning_effort": "low",
                "max_completion_tokens": 600,
                "messages": [
                    {
                        "role": "system",
                        "content": payload["instructions"]
                        + " Rellena con una cadena vacía los campos ajenos a la operación.",
                    },
                    {"role": "user", "content": payload["input"]},
                ],
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "calendar_decision",
                        "strict": True,
                        "schema": schema,
                    },
                },
            },
            timeout=10,
        )
        record_usage(result.get("usage"))
        raw = json.loads(result["choices"][0]["message"]["content"])
        kind = raw["kind"]
        decision = {"kind": kind, **{key: raw[key] for key in DECISION_FIELDS[kind]}}
    except (ProviderError, OSError, IndexError, KeyError, TypeError, ValueError):
        raise CalendarFailure("Calendar backup is unavailable") from None
    return {
        "status": "completed",
        "output": [
            {"content": [{"type": "output_text", "text": json.dumps(decision)}]}
        ],
    }


zone = ZoneInfo(ZONE_NAME)
service = CalendarService(
    GoogleCalendar(
        Path(os.getenv("MOLE_GOOGLE_CREDENTIAL", "/etc/mole-calendar/google.json")),
        zone,
    ),
    interpret,
    zone,
    fallback=interpret_backup,
    observe=observe_tool,
)


def exchanges(args: CalendarText) -> list[dict[str, str]]:
    return [
        {"question": item.question, "answer": item.answer}
        for item in args.respuestas or []
    ]


def compatible_reply(result: CalendarResult, args: CalendarText) -> CalendarResult:
    # Older desktop clients validate the original two-field response strictly.
    if args.respuestas is None:
        result.pop("clarify", None)
    return result


@app.post("/calendario/preparar", dependencies=[Depends(require_token)])
async def prepare(request: Request) -> CalendarResult:
    try:
        args = PrepareRequest.model_validate_json(await bounded_json(request))
    except ValidationError:
        raise HTTPException(422, "Petición de calendario inválida.") from None
    try:
        with observe_request(
            request.headers.get("traceparent"),
            "calendar.prepare" if args.crear else "calendar.list",
        ):
            result = await run_in_threadpool(
                service.prepare, args.texto, args.crear, exchanges(args)
            )
            return compatible_reply(result, args)
    except CalendarFailure:
        raise HTTPException(503, "El calendario no está disponible.") from None


@app.post("/calendario/cancelar/preparar", dependencies=[Depends(require_token)])
async def prepare_cancel(request: Request) -> CalendarResult:
    try:
        args = CalendarText.model_validate_json(await bounded_json(request))
    except ValidationError:
        raise HTTPException(422, "Petición de calendario inválida.") from None
    try:
        with observe_request(
            request.headers.get("traceparent"), "calendar.cancel_preview"
        ):
            result = await run_in_threadpool(
                service.prepare_cancel, args.texto, exchanges(args)
            )
            return compatible_reply(result, args)
    except CalendarFailure:
        raise HTTPException(503, "El calendario no está disponible.") from None


@app.post("/calendario/confirmar", dependencies=[Depends(require_token)])
async def confirm(request: Request) -> dict[str, str | None]:
    try:
        args = ConfirmRequest.model_validate_json(await bounded_json(request))
    except ValidationError:
        raise HTTPException(422, "Confirmación de calendario inválida.") from None
    try:
        with observe_request(request.headers.get("traceparent"), "calendar.confirm"):
            return await run_in_threadpool(service.confirm, args.borrador)
    except DraftExpired:
        raise HTTPException(409, "La propuesta ya no está disponible.") from None
    except CalendarFailure:
        raise HTTPException(
            502, "Comprueba la agenda antes de volver a intentarlo."
        ) from None
