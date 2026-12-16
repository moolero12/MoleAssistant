"""The capability registry shared by the graph and LangChain tools."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import cast

from .contracts import (
    Arguments,
    Calendar,
    CalendarConfirmation,
    CalendarError,
    CalendarRequest,
    Desktop,
    Intent,
    Mute,
    Notes,
    NotesError,
    OpenApp,
    Reply,
    Volume,
)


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
    desktop: Desktop, notes: Notes | None = None, *, calendar: Calendar | None = None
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
    if calendar is not None:
        registry.update(calendar_capabilities(calendar))
    return registry


def calendar_capabilities(calendar: Calendar) -> dict[str, Capability]:
    def prepare(args: CalendarRequest, *, create: bool) -> Reply:
        try:
            text, draft = calendar.prepare(args.text, create=create)
        except CalendarError as error:
            return Reply(str(error), None, "error")
        if create and draft is not None:
            return Reply(
                text,
                None,
                "confirm",
                follow_up=Intent("confirm_calendar_event", {"draft": draft}),
            )
        return Reply(text, None)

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
            "Guarda un evento previamente confirmado.",
            CalendarConfirmation,
            confirm,
            Reply("Primero confirma la propuesta en la conversación.", None, "denied"),
        ),
    }
