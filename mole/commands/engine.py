"""LangGraph flow and session-local confirmations."""

from dataclasses import asdict, dataclass
from threading import Lock
from time import monotonic
from typing import Any, Literal, TypedDict, cast

from langchain_core.tools import StructuredTool
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from pydantic import ValidationError

from .contracts import Arguments, Desktop, DesktopError, Intent, Reply
from .intents import CANCEL, CONFIRM, normalize, resolve
from .registry import Capability, desktop_capabilities

UNKNOWN = Reply(
    "No he entendido el comando. Di «qué puedes hacer» para ver opciones.",
    "recognition.unknown",
    "unknown",
)
INVALID = Reply(
    "Falta un dato válido para completar la orden.", "error.invalid_command", "invalid"
)
DENIED = Reply("Esa acción no está autorizada.", "error.denied", "denied")
UNLISTED_APP = Reply(
    "No tengo permiso para abrir esa aplicación.", "apps.not_allowed", "denied"
)
CANCELLED = Reply("De acuerdo. Cancelado.", "cancellation.cancelled", "cancelled")
NO_PENDING = Reply(
    "No hay ninguna acción pendiente.", "cancellation.no_pending", "cancelled"
)
EXPIRED = Reply("Ha caducado la confirmación.", "confirmation.expired", "cancelled")
CONFIRM_SECONDS = 20


class Turn(TypedDict, total=False):
    normalized: str
    intent: Intent
    approved: bool
    arguments: Arguments
    reply: Reply


class LocalTool(StructuredTool):
    """Keep local tool inputs outside ambient LangSmith tracing."""

    def run(self, *args: Any, **kwargs: Any) -> Any:
        with tracing_context(enabled=False):
            return super().run(*args, **kwargs)

    async def arun(self, *args: Any, **kwargs: Any) -> Any:
        with tracing_context(enabled=False):
            return await super().arun(*args, **kwargs)


class CommandEngine:
    def __init__(
        self, desktop: Desktop, *, allowed: frozenset[str] | None = None
    ) -> None:
        self._registry = desktop_capabilities(desktop)
        self._allowed = frozenset(self._registry) if allowed is None else allowed
        graph = StateGraph(Turn)
        graph.add_node("resolve_intent", self._resolve)
        graph.add_node("validate", self._validate)
        graph.add_node("authorize", self._authorize)
        graph.add_node("execute", self._execute)
        graph.add_node("respond", self._respond)
        graph.add_edge(START, "resolve_intent")
        graph.add_conditional_edges("resolve_intent", self._after_resolution)
        graph.add_conditional_edges("validate", self._after_validation)
        graph.add_conditional_edges("authorize", self._after_authorization)
        graph.add_edge("execute", "respond")
        graph.add_edge("respond", END)
        self._graph = graph.compile()

    def _resolve(self, state: Turn) -> Turn:
        intent = state.get("intent") or resolve(state.get("normalized", ""))
        return {"intent": intent} if intent is not None else {"reply": UNKNOWN}

    def _validate(self, state: Turn) -> Turn:
        intent = state["intent"]
        capability = self._registry.get(intent.name)
        if capability is None:
            return {"reply": DENIED}
        try:
            return {"arguments": capability.schema.model_validate(intent.arguments)}
        except ValidationError:
            if intent.name == "open_app" and intent.arguments == {"app": "unsupported"}:
                return {"reply": UNLISTED_APP}
            return {"reply": INVALID}

    def _authorize(self, state: Turn) -> Turn:
        name = state["intent"].name
        if name not in self._allowed:
            return {"reply": DENIED}
        confirmation = self._registry[name].confirmation
        if confirmation is not None and not state.get("approved", False):
            return {"reply": confirmation}
        return {}

    def _execute(self, state: Turn) -> Turn:
        try:
            return {
                "reply": self._registry[state["intent"].name].handler(
                    state["arguments"]
                )
            }
        except DesktopError as error:
            return {"reply": error.reply}

    def _respond(self, state: Turn) -> Turn:
        if (
            state.get("intent") == Intent("help")
            and state["reply"].status == "ok"
            and self._allowed != frozenset(self._registry)
        ):
            available = [
                item.description
                for name, item in self._registry.items()
                if name in self._allowed
            ]
            return {"reply": Reply(" ".join(available), None)}
        return {"reply": state["reply"]}

    @staticmethod
    def _after_resolution(turn: Turn) -> Literal["respond", "validate"]:
        return "respond" if "reply" in turn else "validate"

    @staticmethod
    def _after_validation(turn: Turn) -> Literal["respond", "authorize"]:
        return "respond" if "reply" in turn else "authorize"

    @staticmethod
    def _after_authorization(turn: Turn) -> Literal["respond", "execute"]:
        return "respond" if "reply" in turn else "execute"

    def _invoke(self, turn: Turn) -> Turn:
        # A local turn never inherits remote tracing from the caller's environment.
        with tracing_context(enabled=False):
            return cast(Turn, self._graph.invoke(turn))

    def tools(self) -> tuple[StructuredTool, ...]:
        return tuple(
            self._tool(name, cap)
            for name, cap in self._registry.items()
            if name in self._allowed
        )

    def _tool(self, name: str, cap: Capability) -> StructuredTool:
        def invoke(**arguments: object) -> dict[str, object]:
            turn = self._invoke({"intent": Intent(name, arguments)})
            return asdict(turn["reply"])

        return LocalTool.from_function(
            invoke,
            name=name,
            description=cap.description,
            # Advertise the registry schema but validate every payload in the graph.
            args_schema=cap.schema.model_json_schema(),
            infer_schema=False,
        )


@dataclass(frozen=True)
class Pending:
    intent: Intent
    expires: float


class CommandSession:
    def __init__(self, engine: CommandEngine) -> None:
        self._engine = engine
        self._pending: Pending | None = None
        self._lock = Lock()

    def handle(self, text: str) -> Reply:
        normalized = normalize(text)
        with self._lock:
            # Every subsequent turn consumes the previous request, including a failed one.
            pending, self._pending = self._pending, None
            if normalized in CONFIRM | CANCEL:
                if pending is None:
                    return NO_PENDING
                if monotonic() >= pending.expires:
                    return EXPIRED
                if normalized in CANCEL:
                    return CANCELLED
                return self._engine._invoke(
                    {"intent": pending.intent, "approved": True}
                )["reply"]

            turn = self._engine._invoke({"normalized": normalized})
            reply = turn["reply"]
            if reply.status == "confirm":
                self._pending = Pending(turn["intent"], monotonic() + CONFIRM_SECONDS)
            return reply
