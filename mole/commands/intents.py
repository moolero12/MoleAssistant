"""Deterministic Spanish command recognition using complete utterances."""

import re
import unicodedata

from .contracts import Intent
from .timer_intents import resolve_timer

OPEN_APP = re.compile(
    r"(?:y )?(?:abre(?:me|s)?|abrir|abras|arranca|arrancar|inicia|iniciar|"
    r"lanza|lanzar|pon en marcha) (.+)"
)
NOTE_REQUEST = re.compile(
    r"(?:resume(?:me)?|resumir|haz(?:me)? un resumen de|dame un resumen de|"
    r"ponme al dia con|revisa(?:me)?) (?:las )?notas(?: del proyecto)?(?: y .+)?"
)
APP_NAMES = {
    "navegador": "browser",
    "navegador web": "browser",
    "calculadora": "calculator",
    "csgo": "counter_strike",
    "cs go": "counter_strike",
    "ce ese go": "counter_strike",
    "cs2": "counter_strike",
    "cs 2": "counter_strike",
    "counter": "counter_strike",
    "counter strike": "counter_strike",
    "counter strike 2": "counter_strike",
    "counter strike dos": "counter_strike",
    "counter strike global offensive": "counter_strike",
    "visual studio code": "vscode",
    "vs code": "vscode",
    "vscode": "vscode",
    "visual estudio code": "vscode",
    "editor de codigo": "vscode",
    "la calculadora de windows": "calculator",
    "calculadora de windows": "calculator",
}
PHRASES = {
    ("hola", "buenas", "buenos dias", "buenas tardes", "buenas noches"): Intent(
        "greet"
    ),
    (
        "que puedes hacer",
        "ayuda",
        "que sabes hacer",
        "que comandos tienes",
        "en que me puedes ayudar",
        "que funciones tienes",
        "para que sirves",
    ): Intent("help"),
    (
        "sube el volumen",
        "aumenta el volumen",
        "mas volumen",
        "sube el sonido",
        "subeme el volumen",
        "subir el volumen",
        "subas el volumen",
        "sube un poco el volumen",
        "se oye muy bajo",
    ): Intent("change_volume", {"direction": "up"}),
    (
        "baja el volumen",
        "reduce el volumen",
        "menos volumen",
        "baja el sonido",
        "bajame el volumen",
        "bajar el volumen",
        "bajes el volumen",
        "baja un poco el volumen",
    ): Intent("change_volume", {"direction": "down"}),
    (
        "silencia el ordenador",
        "silencia el sonido",
        "quita el sonido",
        "mute",
        "ponlo en silencio",
        "deja el ordenador en silencio",
        "silenciar el ordenador",
    ): Intent("set_mute", {"muted": True}),
    (
        "activa el sonido",
        "restaura el sonido",
        "quita el silencio",
        "desactiva el silencio",
        "vuelve a activar el sonido",
        "quita el mute",
    ): Intent("set_mute", {"muted": False}),
    (
        "vuelve al modo de espera",
        "vuelve a la espera",
        "modo de espera",
        "descansa",
        "quedate a la espera",
    ): Intent("standby"),
    (
        "cierra el asistente",
        "cierra la aplicacion",
        "sal del asistente",
        "apaga mole",
        "cierra la app",
        "termina la aplicacion",
        "cerrar la aplicacion",
    ): Intent("shutdown"),
    (
        "resume las notas",
        "resume las notas del proyecto",
        "puedes resumir las notas del proyecto",
        "hazme un resumen de las notas",
        "hazme un resumen de las notas del proyecto",
        "dame un resumen de las notas del proyecto",
        "revisa las notas del proyecto y dime que hemos decidido que queda pendiente y que deberiamos hacer primero",
    ): Intent("summarize_notes"),
}
ALIASES = {alias: intent for aliases, intent in PHRASES.items() for alias in aliases}
CONFIRM = frozenset(
    {"si", "confirmo", "adelante", "si cierra", "si confirmo", "confirmalo", "si hazlo"}
)
CANCEL = frozenset(
    {
        "no",
        "cancela",
        "cancelar",
        "olvidalo",
        "no cierres",
        "anula",
        "no lo hagas",
        "dejalo",
    }
)


def normalize(text: str) -> str:
    if len(text) > 256:
        return ""
    folded = unicodedata.normalize("NFKD", text.casefold())
    words = "".join(char for char in folded if not unicodedata.combining(char))
    # ASR may use decimal notation. Preserve it until the duration parser.
    words = re.sub(
        r"(?<![\d.,])([1-9][0-9]{0,2}(?:\.[0-9]{3})+)(?![\d.,])",
        lambda match: match[0].replace(".", ""),
        words,
    )
    words = re.sub(r"(?<=\d)[,.](?=\d)", " coma ", words)
    words = re.sub(r"(?<!\w)[-−] *(?=\d)", " menos ", words)
    words = " ".join(re.sub(r"[^a-z0-9 ]", " ", words).split())
    # Only strip politeness and the assistant's name at utterance boundaries.
    words = words.removeprefix("por favor ").removesuffix(" por favor")
    words = words.removeprefix("mole ").removeprefix("por favor ")
    if words != "apaga mole":
        words = words.removesuffix(" mole")
    words = re.sub(
        r"^(?:me puedes|me podrias|puedes|podrias|quiero que(?: me)?|"
        r"me gustaria que(?: me)?|a ver si puedes) ",
        "",
        words,
    )
    return words


def resolve(normalized: str) -> Intent | None:
    known = ALIASES.get(normalized)
    if known is not None:
        return known
    if NOTE_REQUEST.fullmatch(normalized):
        return Intent("summarize_notes")
    timer = resolve_timer(normalized)
    if timer is not None:
        return timer
    match = OPEN_APP.fullmatch(normalized)
    if match is None:
        return None
    app = match[1].removeprefix("el ").removeprefix("la ")
    # Unlisted names reach schema validation as a fixed rejected value.
    return Intent("open_app", {"app": APP_NAMES.get(app, "unsupported")})
