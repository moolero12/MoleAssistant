"""The capability registry shared by the graph and LangChain tools."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import cast

from ..timers import MAX_TIMER_SECONDS, Timers, duration_text
from .contracts import (
    Arguments,
    Calendar,
    CalendarAnswer,
    CalendarConfirmation,
    CalendarError,
    CalendarRequest,
    Desktop,
    FollowUpAnswers,
    Intent,
    Mute,
    Notes,
    NotesError,
    OpenApp,
    Reply,
    Research,
    ResearchError,
    ResearchQuery,
    StartTimer,
    TimerTarget,
    Volume,
)
from .intents import normalize
from .timer_intents import duration_seconds, number_value, resolve_timer


@dataclass(frozen=True)
class Capability:
    description: str
    schema: type[Arguments]
    handler: Callable[[Arguments], Reply]
    confirmation: Reply | None = None
    announce_wait: bool = False


def capability[Input: Arguments](
    description: str,
    schema: type[Input],
    execute: Callable[[Input], Reply],
    confirmation: Reply | None = None,
    *,
    announce_wait: bool = False,
) -> Capability:
    # The graph validates against the paired schema before calling this handler.
    return Capability(
        description,
        schema,
        lambda args: execute(cast(Input, args)),
        confirmation,
        announce_wait,
    )


APP_REPLIES = {
    "browser": Reply("He abierto el navegador.", "apps.browser_opened"),
    "calculator": Reply("He abierto la calculadora.", "apps.calculator_opened"),
    "vscode": Reply("He abierto Visual Studio Code.", "apps.vscode_opened"),
}
HELP = Reply(
    "Puedo abrir el navegador, la calculadora y Visual Studio Code, ajustar el sonido o volver a la espera.",
    "help.capabilities",
)


def desktop_capabilities(
    desktop: Desktop,
    notes: Notes | None = None,
    timers: Timers | None = None,
    *,
    calendar: Calendar | None = None,
    research: Research | None = None,
) -> dict[str, Capability]:
    def open_app(args: OpenApp) -> Reply:
        desktop.open_app(args.app)
        return APP_REPLIES[args.app]

    def change_volume(args: Volume) -> Reply:
        changed = desktop.change_volume(args.direction)
        if args.direction == "up":
            if changed:
                return Reply("He subido el volumen.", "audio.volume_up")
            return Reply("El volumen ya está al máximo.", "audio.volume_max")
        if changed:
            return Reply("He bajado el volumen.", "audio.volume_down")
        return Reply("El volumen ya está al mínimo.", "audio.volume_min")

    def set_mute(args: Mute) -> Reply:
        desktop.set_mute(args.muted)
        if args.muted:
            return Reply("He silenciado el sonido.", "audio.sound_off")
        return Reply("He activado el sonido.", "audio.sound_on")

    registry = {
        "greet": capability(
            "Saluda.",
            Arguments,
            lambda _: Reply("Hola. ¿Qué necesitas?", "greeting.hello"),
        ),
        "help": capability("Explica qué puedes hacer.", Arguments, lambda _: HELP),
        "open_app": capability(
            "Abre el navegador, la calculadora o VS Code.", OpenApp, open_app
        ),
        "change_volume": capability(
            "Sube o baja el volumen un paso.", Volume, change_volume
        ),
        "set_mute": capability(
            "Silencia o activa el audio del ordenador.", Mute, set_mute
        ),
        "standby": capability(
            "Vuelve a la espera.",
            Arguments,
            lambda _: Reply("Vuelvo a la espera.", "standby.ready"),
        ),
        "shutdown": capability(
            "Cierra M.O.L.E. con confirmación local.",
            Arguments,
            lambda _: Reply(
                "Cerrando Mole. Hasta luego.", "shutdown.goodbye", close=True
            ),
            Reply("¿Quieres cerrar el asistente?", "shutdown.confirm", "confirm"),
        ),
    }
    if notes is not None:

        def summarize_notes(_: Arguments) -> Reply:
            try:
                summary = notes.summarize()
            except NotesError as error:
                return Reply(str(error), None, "error")
            label = (
                "OpenClaw" if summary.ruta == "openclaw" else "Groq directo (respaldo)"
            )
            sources = ", ".join(summary.fuentes)
            return Reply(
                f"Resumen · {label}\n\n{summary.resumen}\n\nFuentes: {sources}",
                None,
                speech_text=summary.resumen,
            )

        # The provider is installed only for sessions that opt in to remote notes.
        registry["summarize_notes"] = capability(
            "Resume las notas del proyecto.",
            Arguments,
            summarize_notes,
            announce_wait=True,
        )
        registry["help"] = capability(
            "Explica qué puedes hacer.",
            Arguments,
            lambda _: Reply(
                f"{HELP.text} También puedes decir «resume las notas del proyecto».",
                None,
            ),
        )
    if timers is not None:
        registry.update(timer_capabilities(timers))
        existing_help = registry["help"]

        def explain(args: Arguments) -> Reply:
            help_text = existing_help.handler(args).text
            text = f"{help_text} También puedo poner y consultar temporizadores."
            return Reply(text, HELP.clip, speech_text=text)

        registry["help"] = capability(existing_help.description, Arguments, explain)
    if calendar is not None:
        registry.update(calendar_capabilities(calendar))
        calendar_help = registry["help"]

        def explain_calendar(args: Arguments) -> Reply:
            help_text = calendar_help.handler(args).text
            text = f"{help_text} También puedo consultar Google Calendar, preparar eventos y cancelar los personales."
            return Reply(text, HELP.clip, speech_text=text)

        registry["help"] = capability(
            calendar_help.description, Arguments, explain_calendar
        )
    if research is not None:
        registry["research_web"] = web_capability(research)
        previous_help = registry["help"]

        def explain_web(args: Arguments) -> Reply:
            text = (
                previous_help.handler(args).text
                + " También puedo buscar información en internet."
            )
            return Reply(text, HELP.clip, speech_text=text)

        registry["help"] = capability(previous_help.description, Arguments, explain_web)
    return registry


def web_capability(research: Research) -> Capability:
    def investigate(args: ResearchQuery) -> Reply:
        try:
            answer = research.investigate(args.query)
        except ResearchError as error:
            return Reply(str(error), None, "error")
        # Source URLs stay visible for verification without interrupting the narration.
        sources = "\n".join(
            f"- {source.url}"
            if source.title == source.url
            else f"- {source.title}\n  {source.url}"
            for source in answer.sources
        )
        return Reply(
            f"{answer.text}\n\n## Fuentes\n{sources}", None, speech_text=answer.text
        )

    return capability(
        "Busca información pública y devuelve un resumen con fuentes.",
        ResearchQuery,
        investigate,
        announce_wait=True,
    )


def timer_capabilities(timers: Timers) -> dict[str, Capability]:
    empty = Reply("No hay temporizadores activos.", "timer.empty")
    missing = Reply("No encuentro ese temporizador activo.", "timer.missing", "invalid")

    def start(args: StartTimer) -> Reply:
        number = timers.start(args.seconds)
        if number is None:
            return Reply(
                "Ya tienes tres temporizadores activos.", "timer.limit", "invalid"
            )
        return Reply(
            f"Temporizador {number} en marcha durante {duration_text(args.seconds)}.",
            "timer.started",
        )

    def list_active(args: TimerTarget) -> Reply:
        active = timers.active()
        if args.number is not None:
            active = tuple(item for item in active if item[0] == args.number)
            if not active:
                return missing
        if not active:
            return empty
        text = " ".join(
            f"Temporizador {number}. Tiempo restante: {duration_text(seconds)}."
            for number, seconds in active
        )
        return Reply(text, "timer.remaining", speech_text=text)

    def cancel(args: TimerTarget) -> Reply:
        number = args.number
        if number is None:
            active = timers.active()
            if not active:
                return empty
            if len(active) > 1:
                return Reply(
                    "Hay varios temporizadores. Dime el número que quieres cancelar.",
                    "timer.choose",
                    "clarify",
                    follow_up=Intent("complete_timer_cancel", {}),
                )
            number = active[0][0]
        if not timers.cancel(number):
            return missing
        return Reply(f"Temporizador {number} cancelado.", "cancellation.cancelled")

    def finish_duration(args: FollowUpAnswers) -> Reply:
        words = normalize(args.answers[-1].answer) if args.answers else ""
        repeated = resolve_timer(words)
        seconds = (
            int(str(repeated.arguments["seconds"]))
            if repeated is not None and repeated.name == "start_timer"
            else duration_seconds(words.removeprefix("de "))
        )
        if 1 <= seconds <= MAX_TIMER_SECONDS:
            return start(StartTimer(seconds=seconds))
        return Reply(
            "Dime una duración de entre un segundo y veinticuatro horas.",
            "timer.invalid",
            "clarify",
            follow_up=Intent("complete_timer_duration", args.model_dump()),
        )

    def finish_cancel(args: FollowUpAnswers) -> Reply:
        words = normalize(args.answers[-1].answer) if args.answers else ""
        repeated = resolve_timer(words)
        number = (
            int(str(repeated.arguments.get("number", 0)))
            if repeated is not None and repeated.name == "cancel_timer"
            else number_value(
                words.removeprefix("el ")
                .removeprefix("temporizador ")
                .removeprefix("numero ")
            )
        )
        if number > 0 and any(active == number for active, _ in timers.active()):
            return cancel(TimerTarget(number=number))
        return Reply(
            "Dime el número de un temporizador que siga activo.",
            None,
            "clarify",
            follow_up=Intent("complete_timer_cancel", args.model_dump()),
        )

    return {
        "start_timer": capability("Inicia un temporizador local.", StartTimer, start),
        "list_timers": capability(
            "Consulta los temporizadores.", TimerTarget, list_active
        ),
        "cancel_timer": capability("Cancela un temporizador.", TimerTarget, cancel),
        "complete_timer_duration": capability(
            "Completa la duración del temporizador.", FollowUpAnswers, finish_duration
        ),
        "complete_timer_cancel": capability(
            "Identifica qué temporizador cancelar.", FollowUpAnswers, finish_cancel
        ),
    }


def calendar_capabilities(calendar: Calendar) -> dict[str, Capability]:
    def draft_reply(
        answer: CalendarAnswer, action: str, args: CalendarRequest
    ) -> Reply:
        text, draft = answer.text, answer.draft
        if answer.clarify:
            return Reply(
                text, None, "clarify", follow_up=Intent(action, args.model_dump())
            )
        if draft is None:
            return Reply(text, None)
        return Reply(
            text,
            None,
            "confirm",
            follow_up=Intent("confirm_calendar_event", {"draft": draft}),
        )

    def prepare(args: CalendarRequest, *, create: bool) -> Reply:
        try:
            answer = calendar.prepare(args.text, create=create, answers=args.answers)
        except CalendarError as error:
            return Reply(str(error), None, "error")
        if not create and answer.draft is not None:
            return Reply(
                "No he podido interpretar la consulta de calendario.", None, "error"
            )
        action = "prepare_calendar_event" if create else "list_calendar_events"
        return draft_reply(answer, action, args)

    def prepare_cancel(args: CalendarRequest) -> Reply:
        try:
            answer = calendar.prepare_cancel(args.text, answers=args.answers)
            return draft_reply(answer, "prepare_calendar_cancellation", args)
        except CalendarError as error:
            return Reply(str(error), None, "error")

    def confirm(args: CalendarConfirmation) -> Reply:
        try:
            return Reply(calendar.confirm(args.draft), None)
        except CalendarError as error:
            return Reply(str(error), None, "error")

    return {
        "list_calendar_events": capability(
            "Consulta la agenda de Google Calendar.",
            CalendarRequest,
            lambda args: prepare(args, create=False),
            announce_wait=True,
        ),
        "prepare_calendar_event": capability(
            "Prepara un evento de Google Calendar.",
            CalendarRequest,
            lambda args: prepare(args, create=True),
            announce_wait=True,
        ),
        "confirm_calendar_event": capability(
            "Aplica un cambio de calendario previamente confirmado.",
            CalendarConfirmation,
            confirm,
            Reply("Primero confirma la propuesta en la conversación.", None, "denied"),
        ),
        "prepare_calendar_cancellation": capability(
            "Busca un evento personal para cancelar y prepara su confirmación.",
            CalendarRequest,
            prepare_cancel,
            announce_wait=True,
        ),
    }
