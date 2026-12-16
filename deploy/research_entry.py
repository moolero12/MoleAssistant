"""Private FastAPI endpoint for OpenClaw-backed web research."""

from threading import Lock

from app import (
    GROQ_MODEL,
    GROQ_URL,
    ProviderError,
    app,
    credential,
    provider_json,
    require_token,
)
from calendar_entry import bounded_json
from conversation_text import conversation_text
from fastapi import Depends, HTTPException, Request
from mole_api_observability import observe_provider, observe_request, record_usage
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from research_service import ResearchUnavailable, WebResearch
from starlette.concurrency import run_in_threadpool


class ResearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    consulta: str = Field(min_length=3, max_length=256)


@observe_provider("openclaw", role="search")
def search(payload: dict) -> dict:
    # This gateway has its own token and no access to the primary agent workspace.
    return provider_json(
        "http://127.0.0.1:18790/tools/invoke",
        credential("research-token"),
        payload,
        timeout=16,
    )


@observe_provider("groq_directo", model=GROQ_MODEL, role="summarize")
def summarize(messages: list[dict[str, str]]) -> str:
    payload = {
        "model": GROQ_MODEL,
        "messages": messages,
        "reasoning_effort": "low",
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "public_research",
                "strict": True,
                "schema": {
                    "type": "object",
                    "properties": {
                        "resumen": {"type": "string"},
                        "fuentes": {"type": "array", "items": {"type": "integer"}},
                    },
                    "required": ["resumen", "fuentes"],
                    "additionalProperties": False,
                },
            },
        },
        "max_completion_tokens": 1300,
    }
    data = provider_json(
        GROQ_URL, credential("groq-env").split("=", 1)[1], payload, timeout=25
    )
    record_usage(data.get("usage"))
    try:
        return data["choices"][0]["message"]["content"]
    except (IndexError, TypeError, KeyError):
        raise ResearchUnavailable from None


research = WebResearch(search, summarize, conversation_text)
slot = Lock()


@app.post("/investigar", dependencies=[Depends(require_token)])
async def investigate(request: Request) -> dict:
    try:
        args = ResearchRequest.model_validate_json(await bounded_json(request))
    except ValidationError:
        raise HTTPException(422, "Consulta web inválida.") from None
    if not slot.acquire(blocking=False):
        raise HTTPException(503, "Ya hay una búsqueda en curso.")
    try:
        with observe_request(request.headers.get("traceparent"), "research"):
            return await run_in_threadpool(research.run, args.consulta)
    except (ResearchUnavailable, ProviderError, OSError, IndexError):
        raise HTTPException(
            503, "No he podido contrastar la búsqueda con fuentes."
        ) from None
    finally:
        slot.release()
