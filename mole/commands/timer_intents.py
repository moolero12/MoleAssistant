"""Recognize complete Spanish utterances for the local timer capabilities."""

import re

from .contracts import Intent

SMALL_NUMBERS = {
    word: index
    for index, word in enumerate(
        [
            "cero",
            "uno",
            "dos",
            "tres",
            "cuatro",
            "cinco",
            "seis",
            "siete",
            "ocho",
            "nueve",
            "diez",
            "once",
            "doce",
            "trece",
            "catorce",
            "quince",
            "dieciseis",
            "diecisiete",
            "dieciocho",
            "diecinueve",
            "veinte",
            "veintiuno",
            "veintidos",
            "veintitres",
            "veinticuatro",
            "veinticinco",
            "veintiseis",
            "veintisiete",
            "veintiocho",
            "veintinueve",
        ]
    )
}
SMALL_NUMBERS.update(un=1, una=1, veintiun=21, veintiuna=21)
TENS = {
    word: index * 10
    for index, word in enumerate(
        [
            "treinta",
            "cuarenta",
            "cincuenta",
            "sesenta",
            "setenta",
            "ochenta",
            "noventa",
        ],
        3,
    )
}
UNIT_SECONDS = {"hora": 3600, "minuto": 60, "segundo": 1}
START_TIMER = re.compile(
    r"(?:pon|programa|crea|inicia|activa) (?:un |el )?temporizador"
    r"(?: (?:de |para )?(.+))?"
)
DURATION_PART = re.compile(r"(.+?) (horas?|minutos?|segundos?)(?: y | |$)")
QUERY_TIMER = re.compile(
    r"(?:cuanto (?:tiempo )?(?:queda|falta)(?: (?:en el|en un|para el|del|de) "
    r"temporizador(?: (?:numero )?(.+))?)?|"
    r"(?:(?:dime|muestra|lista) (?:los )?)?temporizadores(?: activos)?)"
)
CANCEL_TIMER = re.compile(
    r"(?:cancela(?:r)?|elimina|deten) (?:el |un )?temporizador(?: (?:numero )?(.+))?"
    r"|cancelalo"
)


def number_value(words: str) -> int:
    if words.isascii() and words.isdecimal():
        return int(words)
    if words in SMALL_NUMBERS:
        return SMALL_NUMBERS[words]
    tens, separator, units = words.partition(" y ")
    digit = SMALL_NUMBERS.get(units, 0)
    if tens in TENS and (not separator or 1 <= digit <= 9):
        return TENS[tens] + digit
    return -1


def duration_seconds(words: str) -> int:
    if words == "medio minuto":
        return 30
    if words == "media hora":
        return 1800
    if words == "un cuarto de hora":
        return 900

    extra = 0
    for suffix, amount in ((" minuto y medio", 30), (" hora y media", 1800)):
        if words.endswith(suffix):
            words = words.removesuffix(suffix) + suffix.split(" y ")[0]
            extra = amount
            break
    total = extra
    units: set[str] = set()
    offset = 0
    for part in DURATION_PART.finditer(words):
        unit = part[2].removesuffix("s")
        amount = number_value(part[1])
        if part.start() != offset or unit in units or amount < 0:
            return 0
        units.add(unit)
        total += amount * UNIT_SECONDS[unit]
        offset = part.end()
    return total if offset == len(words) else 0


def resolve_timer(normalized: str) -> Intent | None:
    if match := START_TIMER.fullmatch(normalized):
        return Intent("start_timer", {"seconds": duration_seconds(match[1] or "")})
    if match := QUERY_TIMER.fullmatch(normalized):
        return Intent(
            "list_timers", {"number": number_value(match[1])} if match[1] else {}
        )
    if match := CANCEL_TIMER.fullmatch(normalized):
        return Intent(
            "cancel_timer", {"number": number_value(match[1])} if match[1] else {}
        )
    return None
