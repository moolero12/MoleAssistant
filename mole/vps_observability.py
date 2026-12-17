"""Private Langfuse instrumentation for authenticated VPS operations."""

import logging
import os
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache, wraps
from importlib import import_module
from pathlib import Path
from typing import Any, Literal, get_args

LOGGER = logging.getLogger(__name__)
TRACEPARENT = re.compile(r"00-([0-9a-f]{32})-([0-9a-f]{16})-01")
CURRENT_REQUEST: ContextVar[Any] = ContextVar("mole_api_observation", default=None)
CURRENT_PROVIDER: ContextVar[tuple[Any, bool] | None] = ContextVar(
    "mole_api_provider", default=None
)
RequestKind = Literal[
    "notes",
    "calendar.list",
    "calendar.prepare",
    "calendar.cancel_preview",
    "calendar.confirm",
    "research",
    "interpretation",
]
ToolKind = Literal[
    "calendar.local_date",
    "google_calendar.list",
    "google_calendar.find",
    "google_calendar.create",
    "google_calendar.delete",
    "calendar.fallback",
]
REQUEST_SPANS = frozenset(f"mole.fastapi.{kind}" for kind in get_args(RequestKind))
TOOL_SPANS = frozenset(f"mole.{kind}" for kind in get_args(ToolKind))
PROVIDER_SPANS = {"mole.openclaw", "mole.groq_directo"}


@lru_cache(maxsize=2)
def service_client(
    service: str = "mole-api", exported: frozenset[str] | None = None
) -> Any:
    directory = os.getenv("CREDENTIALS_DIRECTORY")
    if not directory or not (path := Path(directory) / "langfuse-env").is_file():
        return None
    try:
        keys = dict(
            line.split("=", 1) for line in path.read_text(encoding="utf-8").splitlines()
        )
        # Keep project credentials on the VPS listener or the private reverse tunnel.
        endpoint = keys.get("LANGFUSE_BASE_URL", "http://127.0.0.1:13000")
        if endpoint not in {"http://127.0.0.1:13000", "http://127.0.0.1:13001"}:
            raise ValueError("Invalid observability endpoint")
        sdk = import_module("langfuse")
        trace = import_module("opentelemetry.sdk.trace")
        resources = import_module("opentelemetry.sdk.resources")
        return sdk.Langfuse(
            public_key=keys["LANGFUSE_PUBLIC_KEY"],
            secret_key=keys["LANGFUSE_SECRET_KEY"],
            base_url=endpoint,
            environment="desktop",
            release=service,
            timeout=2,
            tracer_provider=trace.TracerProvider(
                resource=resources.Resource({"service.name": service})
            ),
            should_export_span=lambda span: (
                span.name in (exported or REQUEST_SPANS | TOOL_SPANS | PROVIDER_SPANS)
            ),
        )
    except Exception:  # noqa: BLE001
        LOGGER.warning("No se pudo inicializar la telemetría del VPS.")
        return None


def _safe_call[T](operation: Callable[..., T], **kwargs: Any) -> T | None:
    try:
        return operation(**kwargs)
    except Exception:  # noqa: BLE001
        LOGGER.warning("No se pudo registrar una observación del VPS.")
        return None


@contextmanager
def observe_request(
    traceparent: str | None, task: RequestKind = "notes"
) -> Iterator[None]:
    match = TRACEPARENT.fullmatch(traceparent or "")
    client = (
        service_client()
        if match and all(int(part, 16) for part in match.groups())
        else None
    )
    if client is None or match is None:
        yield
        return
    span = _safe_call(
        client.start_observation,
        name=f"mole.fastapi.{task}",
        as_type="chain",
        trace_context={"trace_id": match[1], "parent_span_id": match[2]},
        metadata={"task": task},
    )
    token = CURRENT_REQUEST.set(span)
    try:
        yield
    except Exception:
        if span is not None:
            _safe_call(span.update, level="ERROR", status_message="failed")
        raise
    else:
        if span is not None:
            _safe_call(span.update, status_message="ok")
    finally:
        CURRENT_REQUEST.reset(token)
        if span is not None:
            _safe_call(span.end)


def observe_provider[**P, T](
    provider: Literal["openclaw", "groq_directo"],
    *,
    model: str | None = None,
    role: Literal["primary", "fallback", "search", "summarize", "classify"]
    | None = None,
) -> Callable[[Callable[P, T]], Callable[P, T]]:
    def decorate(function: Callable[P, T]) -> Callable[P, T]:
        @wraps(function)
        def observed(*args: P.args, **kwargs: P.kwargs) -> T:
            parent = CURRENT_REQUEST.get()
            if parent is None:
                return function(*args, **kwargs)
            # The legacy notes handler uses Groq exclusively as its fallback.
            actual_role = role or (
                "fallback" if provider == "groq_directo" else "primary"
            )
            settings: dict[str, Any] = {
                "name": f"mole.{provider}",
                "as_type": "tool" if actual_role == "search" else "agent",
                "metadata": {"role": actual_role, "provider": provider},
            }
            if model is not None:
                settings.update(as_type="generation", model=model)
            span = _safe_call(parent.start_observation, **settings)
            token = CURRENT_PROVIDER.set((span, model is not None))
            try:
                value = function(*args, **kwargs)
            except Exception:
                if span is not None:
                    _safe_call(span.update, level="ERROR", status_message="failed")
                raise
            else:
                if span is not None:
                    _safe_call(span.update, status_message="ok")
                return value
            finally:
                CURRENT_PROVIDER.reset(token)
                if span is not None:
                    _safe_call(span.end)

        return observed

    return decorate


@contextmanager
def observe_tool(step: str) -> Iterator[None]:
    parent = CURRENT_REQUEST.get()
    name = f"mole.{step}"
    span = (
        _safe_call(parent.start_observation, name=name, as_type="tool")
        if parent is not None and name in TOOL_SPANS
        else None
    )
    token = CURRENT_REQUEST.set(span if span is not None else parent)
    try:
        yield
    except Exception:
        if span is not None:
            _safe_call(span.update, level="ERROR", status_message="failed")
        raise
    else:
        if span is not None:
            _safe_call(span.update, status_message="ok")
    finally:
        CURRENT_REQUEST.reset(token)
        if span is not None:
            _safe_call(span.end)


def record_usage(usage: object) -> None:
    observation = CURRENT_PROVIDER.get()
    if observation is None or not isinstance(usage, dict):
        return
    span, generation = observation
    if span is None:
        return
    names = {
        "prompt_tokens": "input",
        "completion_tokens": "output",
        "input_tokens": "input",
        "output_tokens": "output",
        "total_tokens": "total",
    }
    counts = {
        target: value
        for field, target in names.items()
        if type(value := usage.get(field)) is int and 0 <= value <= 10_000_000
    }
    if counts:
        # Only generation observations accept Langfuse's native token fields.
        if generation:
            _safe_call(span.update, usage_details=counts)
        else:
            _safe_call(span.update, metadata={"tokens": counts})
