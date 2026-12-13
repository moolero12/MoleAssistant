"""Opt-in timing with a deliberately closed, text-free event schema."""

import argparse
import json
import logging
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import Context, ContextVar
from dataclasses import dataclass, field
from enum import StrEnum
from importlib import import_module
from pathlib import Path
from threading import Lock
from time import perf_counter_ns
from typing import Any, Literal, TypedDict
from urllib.parse import urlsplit
from uuid import uuid4

LOGGER = logging.getLogger(__name__)
DEFAULT_LOG = Path(__file__).resolve().parents[1] / ".mole" / "metrics.jsonl"
RunKind = Literal["voice", "console"]
CAPABILITIES = frozenset(
    {
        "greet",
        "help",
        "open_app",
        "change_volume",
        "set_mute",
        "standby",
        "shutdown",
        "summarize_notes",
    }
)


class Phase(StrEnum):
    CAPTURE = "capture"
    CUE = "cue"
    TRANSCRIPTION = "transcription"
    INTENT = "intent"
    VALIDATION = "validation"
    AUTHORIZATION = "authorization"
    EXECUTION = "execution"
    RESPONSE = "response"
    PLAYBACK = "playback"


class Outcome(StrEnum):
    OK = "ok"
    ERROR = "error"
    CANCELLED = "cancelled"
    NO_SPEECH = "no_speech"
    UNKNOWN = "unknown"
    INVALID = "invalid"
    DENIED = "denied"
    CONFIRM = "confirm"


class PhaseRecord(TypedDict):
    phase: str
    status: str
    offset_ms: float
    elapsed_ms: float
    capability: str | None


class TraceRecord(TypedDict):
    schema_version: int
    session_id: str
    run_id: str
    kind: RunKind
    backend: str
    model: str | None
    status: str
    elapsed_ms: float
    phases: list[PhaseRecord]


@dataclass
class Mark:
    outcome: Outcome = Outcome.OK
    capability: str | None = None


@dataclass
class Run:
    started: int = field(default_factory=perf_counter_ns)
    phases: list[PhaseRecord] = field(default_factory=list)
    outcome: Outcome = Outcome.OK


_CURRENT: ContextVar[Run | None] = ContextVar("mole_metrics", default=None)


def _milliseconds(start: int, end: int) -> float:
    return round((end - start) / 1_000_000, 3)


@contextmanager
def phase(name: Phase, *, capability: str | None = None) -> Iterator[Mark]:
    mark = Mark(capability=capability)
    current = _CURRENT.get()
    if current is None:
        yield mark
        return
    started = perf_counter_ns()
    try:
        yield mark
    except Exception:
        mark.outcome = Outcome.ERROR
        raise
    finally:
        current.phases.append(
            PhaseRecord(
                phase=name.value,
                status=mark.outcome.value,
                offset_ms=_milliseconds(current.started, started),
                elapsed_ms=_milliseconds(started, perf_counter_ns()),
                capability=mark.capability if mark.capability in CAPABILITIES else None,
            )
        )


def finish_as(outcome: Outcome) -> None:
    current = _CURRENT.get()
    if current is not None:
        current.outcome = outcome


class Recorder:
    """Share a session ID and isolate sink failures from application logic."""

    def __init__(
        self,
        *sinks: Callable[[TraceRecord], None],
        kind: RunKind = "voice",
        model: str | None = None,
    ) -> None:
        self._sinks = sinks
        self._failed: set[int] = set()
        self._session_id = uuid4().hex
        self._kind: RunKind = "voice" if kind == "voice" else "console"
        self._model = model if model in {"base", "small"} else None
        self._lock = Lock()

    @contextmanager
    def turn(self) -> Iterator[None]:
        run = Run()
        token = _CURRENT.set(run)
        try:
            yield
        except KeyboardInterrupt:
            run.outcome = Outcome.CANCELLED
            raise
        except Exception:
            run.outcome = Outcome.ERROR
            raise
        finally:
            _CURRENT.reset(token)
            self._publish(
                TraceRecord(
                    schema_version=1,
                    session_id=self._session_id,
                    run_id=uuid4().hex,
                    kind=self._kind,
                    backend="faster-whisper" if self._model else "deterministic",
                    model=self._model,
                    status=run.outcome.value,
                    elapsed_ms=_milliseconds(run.started, perf_counter_ns()),
                    phases=run.phases,
                )
            )

    def _publish(self, record: TraceRecord) -> None:
        with self._lock:
            for index, sink in enumerate(self._sinks):
                if index in self._failed:
                    continue
                try:
                    sink(record)
                except Exception:  # noqa: BLE001
                    # Third-party SDK and filesystem faults must never fail a voice turn.
                    self._failed.add(index)
                    LOGGER.warning(
                        "No se pudo guardar una salida de métricas de esta sesión."
                    )


class Jsonl:
    def __init__(self, path: Path) -> None:
        self._path = path

    def __call__(self, record: TraceRecord) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as file:
            file.write(
                json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
            )


class LangfuseSink:
    def __init__(self, sdk: Any, client: Any) -> None:
        self._sdk = sdk
        self._client = client

    def __call__(self, record: TraceRecord) -> None:
        # An ambient trace can carry user metadata. Isolate the exported span.
        Context().run(self._send, record)

    def _send(self, record: TraceRecord) -> None:
        with self._sdk.propagate_attributes(session_id=record["session_id"]):
            # Report measured phase latencies as metadata, since export happens after the turn.
            span = self._client.start_observation(
                name="mole.turn",
                as_type="span",
                trace_context={"trace_id": record["run_id"]},
                metadata=record,
                level="ERROR" if record["status"] == Outcome.ERROR else "DEFAULT",
            )
            span.end()

    def flush(self) -> None:
        try:
            self._client.flush()
        except Exception:  # noqa: BLE001
            LOGGER.warning("No se pudieron enviar las métricas pendientes a Langfuse.")


def langfuse_sink() -> LangfuseSink | None:
    public = os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
    secret = os.getenv("LANGFUSE_SECRET_KEY", "").strip()
    if not public or not secret:
        LOGGER.warning(
            "Faltan las credenciales de Langfuse. Se guardarán métricas locales."
        )
        return None
    base_url = (
        os.getenv("LANGFUSE_BASE_URL", "").strip()
        or os.getenv("LANGFUSE_HOST", "").strip()
        or "https://cloud.langfuse.com"
    )
    try:
        endpoint = urlsplit(base_url)
        if (
            endpoint.scheme != "https"
            or not endpoint.hostname
            or endpoint.port == 0
            or endpoint.username is not None
            or endpoint.password is not None
            or endpoint.query
            or endpoint.fragment
            or any(character.isspace() or character == "\\" for character in base_url)
        ):
            raise ValueError("Invalid Langfuse endpoint")
    except ValueError:
        LOGGER.warning(
            "Langfuse requiere una URL HTTPS válida. Se guardarán métricas locales."
        )
        return None
    try:
        sdk = import_module("langfuse")
        trace = import_module("opentelemetry.sdk.trace")
        resources = import_module("opentelemetry.sdk.resources")
        # Isolate application observations from SDK auto-instrumentation and ambient resources.
        provider = trace.TracerProvider(
            resource=resources.Resource({"service.name": "mole"})
        )
        client = sdk.Langfuse(
            public_key=public,
            secret_key=secret,
            base_url=base_url,
            # Use explicit labels so the SDK cannot attach identifiers from the environment.
            environment="desktop",
            release="mole-local",
            timeout=2,
            tracer_provider=provider,
            should_export_span=lambda span: span.name == "mole.turn",
        )
    except Exception:  # noqa: BLE001
        LOGGER.warning("Langfuse no está disponible. Se guardarán métricas locales.")
        return None
    return LangfuseSink(sdk, client)


def configure(
    metrics: Path | None, remote: bool, *, kind: RunKind, model: str | None = None
) -> tuple[Recorder | None, Callable[[], None] | None]:
    if metrics is None:
        return None, None
    local = Jsonl(metrics)
    external = langfuse_sink() if remote else None
    if external is None:
        return Recorder(local, kind=kind, model=model), None
    return Recorder(local, external, kind=kind, model=model), external.flush


def metrics_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--metrics",
        action="store_true",
        help="Guarda métricas locales sin texto ni audio.",
    )
    parser.add_argument(
        "--langfuse",
        action="store_true",
        help="Añade el envío opcional de métricas a Langfuse.",
    )
