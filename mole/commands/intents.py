"""Deterministic Spanish command recognition using complete utterances."""

import re
import unicodedata

from .contracts import Intent
from .timer_intents import resolve_timer

OPEN_APP = re.compile(
    r"(?:y )?(?:abre|abrir|puedes abrir|podrias abrir|arranca|inicia|pon en marcha) (.+)"
)
APP_NAMES = {
    "navegador": "browser",
    "navegador web": "browser",
    "calculadora": "calculator",
    "visual studio code": "vscode",
    "vs code": "vscode",
    "vscode": "vscode",
    "visual estudio code": "vscode",
}
PHRASES = {
    ("hola", "buenas", "buenos dias", "buenas tardes", "buenas noches"): Intent(
        "greet"
    ),
    ("que puedes hacer", "ayuda", "que sabes hacer", "que comandos tienes"): Intent(
        "help"
    ),
    ("sube el volumen", "aumenta el volumen", "mas volumen", "sube el sonido"): Intent(
        "change_volume", {"direction": "up"}
    ),
    ("baja el volumen", "reduce el volumen", "menos volumen", "baja el sonido"): Intent(
        "change_volume", {"direction": "down"}
    ),
    ("silencia el ordenador", "silencia el sonido", "quita el sonido", "mute"): Intent(
        "set_mute", {"muted": True}
    ),
    (
        "activa el sonido",
        "restaura el sonido",
        "quita el silencio",
        "desactiva el silencio",
    ): Intent("set_mute", {"muted": False}),
    (
        "vuelve al modo de espera",
        "vuelve a la espera",
        "modo de espera",
        "descansa",
    ): Intent("standby"),
    (
        "cierra el asistente",
        "cierra la aplicacion",
        "sal del asistente",
        "apaga mole",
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
CONFIRM = frozenset({"si", "confirmo", "adelante", "si cierra"})
CANCEL = frozenset({"no", "cancela", "cancelar", "olvidalo", "no cierres", "anula"})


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
    return words


def resolve(normalized: str) -> Intent | None:
    known = ALIASES.get(normalized)
    if known is not None:
        return known
    timer = resolve_timer(normalized)
    if timer is not None:
        return timer
    match = OPEN_APP.fullmatch(normalized)
    if match is None:
        return None
    app = match[1].removeprefix("el ").removeprefix("la ")
    # Unlisted names reach schema validation as a fixed rejected value.
    return Intent("open_app", {"app": APP_NAMES.get(app, "unsupported")})
