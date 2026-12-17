"""Describe only the commands available in the active session."""

from collections.abc import Collection
from itertools import batched

from .contracts import Reply

LOCAL_HELP_CLIP = "help.capabilities"
LOCAL_HELP_TEXT = (
    "Puedo abrir el navegador, la calculadora y Visual Studio Code, ajustar el sonido "
    "y poner, consultar o cancelar temporizadores. También puedo volver a la espera o cerrar la aplicación."
)
LOCAL_ACTIONS = frozenset(
    {
        "open_app",
        "change_volume",
        "set_mute",
        "start_timer",
        "list_timers",
        "cancel_timer",
        "standby",
        "shutdown",
    }
)

# Each item is keyed by its registered action so a channel can omit unavailable features.
HELP_ITEMS = (
    (
        "open_app",
        "Abrir el navegador, la calculadora o Visual Studio Code",
        "Abre la calculadora",
    ),
    ("open_app", "Abrir Counter-Strike desde Steam", "Abre el CSGO"),
    ("change_volume", "Subir o bajar el volumen", "Baja un poco el volumen"),
    ("set_mute", "Silenciar o reactivar el sonido", "Ponlo en silencio"),
    ("start_timer", "Poner temporizadores", "Pon una cuenta atrás de dos minutos"),
    ("list_timers", "Consultar cuánto queda", "¿Cuánto le queda al temporizador uno?"),
    ("cancel_timer", "Cancelar temporizadores", "Para el temporizador dos"),
    ("list_calendar_events", "Consultar Google Calendar", "¿Qué tengo mañana?"),
    (
        "prepare_calendar_event",
        "Crear eventos con confirmación",
        "Agenda un ensayo mañana a las diez",
    ),
    (
        "prepare_calendar_cancellation",
        "Cancelar eventos personales con confirmación",
        "Cancela el evento Ensayo de mañana",
    ),
    (
        "summarize_notes",
        "Resumir las notas del proyecto",
        "Ponme al día con las notas del proyecto",
    ),
    (
        "research_web",
        "Buscar en internet y mostrar las fuentes",
        "Busca en internet las novedades de FastAPI",
    ),
    ("standby", "Volver al modo de espera", "Quédate a la espera"),
    ("shutdown", "Cerrar M.O.L.E. con confirmación", "Cierra la app"),
)


def capability_help(enabled: Collection[str]) -> Reply:
    items = [(label, example) for name, label, example in HELP_ITEMS if name in enabled]
    if not items:
        return Reply("No hay acciones disponibles en esta sesión.", None)
    lines = "\n".join(f"- **{label}.** «{example}»." for label, example in items)
    actions = [label[:1].lower() + label[1:] for label, _ in items]
    narration = "\n".join(
        "Puedo "
        + (", ".join(group[:-1]) + " y " if len(group) > 1 else "")
        + group[-1]
        + "."
        for group in batched(actions, 3)
    )
    guide = ""
    if {
        "prepare_calendar_event",
        "prepare_calendar_cancellation",
        "start_timer",
    }.intersection(enabled):
        guide = "Si te pido un dato o una confirmación, puedes responder directamente."
    return Reply(
        f"## Qué puedo hacer\n{lines}" + (f"\n\n{guide}" if guide else ""),
        LOCAL_HELP_CLIP if LOCAL_ACTIONS.issubset(enabled) else None,
        speech_text=f"{narration}\n{guide}".strip(),
    )
