"""LangGraph flow and session-local confirmations."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from threading import Lock
from time import monotonic
from typing import Any, Literal, Protocol, TypedDict, cast

from langchain_core.tools import StructuredTool
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langsmith import tracing_context
from pydantic import ValidationError

from ..telemetry import Outcome, Phase, finish_as, phase
from ..timers import Timers
from .calendar_intents import calendar_intent
from .contracts import (
    MAX_CLARIFICATIONS,
    Arguments,
    Calendar,
    Desktop,
    DesktopError,
    Intent,
    Notes,
    Reply,
    Research,
)
from .intents import CANCEL, CONFIRM, normalize, resolve
from .interpretation import Classifier, interpret
from .registry import Capability, desktop_capabilities
from .research import research_intent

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


@dataclass(frozen=True)
class TurnContext:
    on_wait: Callable[[], None] | None = None


class GraphNode(Protocol):
    def __call__(self, state: Turn) -> Turn: ...


def _measured(function: GraphNode, metric: Phase) -> GraphNode:
    # Export only enum outcomes and registry names, never the graph state.
    def node(state: Turn) -> Turn:
        with phase(metric) as mark:
            result = function(state)
            intent = result.get("intent") or state.get("intent")
            mark.capability = intent.name if intent is not None else None
            reply = result.get("reply")
            if reply is not None:
                mark.outcome = Outcome(reply.status)
        return result

    return node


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
        self,
        desktop: Desktop,
        *,
        allowed: frozenset[str] | None = None,
        notes: Notes | None = None,
        timers: Timers | None = None,
        calendar: Calendar | None = None,
        research: Research | None = None,
        classifier: Classifier | None = None,
    ) -> None:
        self._registry = desktop_capabilities(
            desktop, notes, timers, calendar=calendar, research=research
        )
        self._allowed = frozenset(self._registry) if allowed is None else allowed
        self._classifier = classifier
        graph = StateGraph(Turn, context_schema=TurnContext)
        graph.add_node("resolve_intent", _measured(self._resolve, Phase.INTENT))
        graph.add_node("validate", _measured(self._validate, Phase.VALIDATION))
        graph.add_node("authorize", _measured(self._authorize, Phase.AUTHORIZATION))
        execute = _measured(self._execute, Phase.EXECUTION)

        def execute_with_notice(state: Turn, runtime: Runtime[TurnContext]) -> Turn:
            # Only authorized capabilities can announce a wait before taking effect.
            context = runtime.context
            if (
                context
                and context.on_wait
                and self._registry[state["intent"].name].announce_wait
            ):
                context.on_wait()
            return execute(state)

        graph.add_node("execute", execute_with_notice)
        graph.add_node("respond", _measured(self._respond, Phase.RESPONSE))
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

    def select_intent(self, text: str, normalized: str) -> Intent | None:
        local = (
            resolve(normalized)
            or research_intent(text)
            or calendar_intent(normalized, text)
        )
        unsupported_app = local == Intent("open_app", {"app": "unsupported"})
        if self._classifier is not None and (local is None or unsupported_app):
            return (
                interpret(
                    self._classifier,
                    text,
                    normalized,
                    self._allowed.intersection(self._registry),
                )
                or local
            )
        return local

    def _validate(self, state: Turn) -> Turn:
        intent = state["intent"]
        capability = self._registry.get(intent.name)
        if capability is None:
            return {"reply": DENIED}
        try:
            return {"arguments": capability.schema.model_validate(intent.arguments)}
        except ValidationError:
            if intent.name == "start_timer":
                return {
                    "reply": Reply(
                        "Dime una duración de entre un segundo y veinticuatro horas.",
                        "timer.invalid",
                        "clarify",
                        follow_up=Intent("complete_timer_duration", {}),
                    )
                }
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

    def _invoke(self, turn: Turn, context: TurnContext | None = None) -> Turn:
        # A local turn never inherits remote tracing from the caller's environment.
        with tracing_context(enabled=False):
            result = cast(Turn, self._graph.invoke(turn, context=context))
        finish_as(Outcome(result["reply"].status))
        return result

    def tools(self) -> tuple[StructuredTool, ...]:
        return tuple(
            self._tool(name, cap)
            for name, cap in self._registry.items()
            if name in self._allowed
        )

    def _tool(self, name: str, cap: Capability) -> StructuredTool:
        def invoke(**arguments: object) -> dict[str, object]:
            turn = self._invoke({"intent": Intent(name, arguments)})
            result = asdict(turn["reply"])
            result.pop("follow_up")
            return result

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
    question: str | None = None


class CommandSession:
    def __init__(self, engine: CommandEngine) -> None:
        self._engine = engine
        self._pending: Pending | None = None
        self._lock = Lock()

    def expects_confirmation(self) -> bool:
        with self._lock:
            return (
                self._pending is not None
                and self._pending.question is None
                and monotonic() < self._pending.expires
            )

    def handle(
        self,
        text: str,
        *,
        on_wait: Callable[[], None] | None = None,
        confirmation_only: bool = False,
    ) -> Reply:
        normalized = normalize(text)
        context = TurnContext(on_wait)
        with self._lock:
            # Every subsequent turn consumes the previous request, including a failed one.
            pending, self._pending = self._pending, None
            if pending is not None and pending.question is not None:
                if monotonic() >= pending.expires:
                    return Reply(
                        "La pregunta ha caducado.", "confirmation.expired", "cancelled"
                    )
                if normalized in CANCEL or not normalized:
                    return CANCELLED
                # Clarification answers never become unrelated commands or approvals.
                arguments = pending.intent.arguments.copy()
                previous = arguments.get("answers")
                arguments["answers"] = [
                    *(previous if isinstance(previous, list) else []),
                    {"question": pending.question, "answer": text.strip()},
                ]
                turn = self._engine._invoke(
                    {"intent": Intent(pending.intent.name, arguments)}, context
                )
                return self._remember(turn)
            if normalized in CONFIRM | CANCEL:
                finish_as(Outcome.CANCELLED)
                if pending is None:
                    return NO_PENDING
                if monotonic() >= pending.expires:
                    return EXPIRED
                if normalized in CANCEL:
                    return CANCELLED
                return self._engine._invoke(
                    {"intent": pending.intent, "approved": True}, context
                )["reply"]

            if confirmation_only:
                # Speech picked up in this short window cannot become a new command.
                finish_as(Outcome.CANCELLED)
                return Reply(
                    "No he oído un «sí» o un «cancela». He descartado la solicitud.",
                    None,
                    "cancelled",
                )

            # Local commands win before a calendar utterance can leave the computer.
            intent = self._engine.select_intent(text, normalized)
            turn = self._engine._invoke(
                {"intent": intent}
                if intent is not None
                else {"normalized": normalized},
                context,
            )
            return self._remember(turn)

    def _remember(self, turn: Turn) -> Reply:
        reply = turn["reply"]
        if reply.status == "confirm":
            self._pending = Pending(
                reply.follow_up or turn["intent"],
                monotonic() + (90 if reply.follow_up else CONFIRM_SECONDS),
            )
        elif reply.status == "clarify" and reply.follow_up is not None:
            answers = reply.follow_up.arguments.get("answers")
            if isinstance(answers, list) and len(answers) >= MAX_CLARIFICATIONS:
                return Reply(
                    "Me faltan datos. Vuelve a pedirlo incluyendo los detalles.",
                    None,
                    "invalid",
                )
            self._pending = Pending(reply.follow_up, monotonic() + 90, reply.text)
        return reply
