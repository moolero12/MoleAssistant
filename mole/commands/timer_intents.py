"""Recognize complete Spanish utterances for the local timer capabilities."""

import re
from fractions import Fraction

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
UNIT_NAMES = {"h": "hora", "min": "minuto", "s": "segundo"}
START_TIMER = re.compile(
    r"(?:pon(?:me|er|es|gas)?|programa(?:r|me)?|crea(?:r|me)?|inicia(?:r)?|activa(?:r)?) "
    r"(?:un |una |el |la )?(?:temporizador|cuenta atras)"
    r"(?: (?:de |para )?(.+))?"
)
DURATION_PART = re.compile(r"(.+?) (horas?|minutos?|segundos?|h|min|s)(?: y | |$)")
QUERY_TIMER = re.compile(
    r"(?:cuanto(?: le)? (?:tiempo )?(?:queda|falta)(?: (?:en el|en un|para el|del|de|al) "
    r"temporizador(?: (?:numero )?(.+))?)?|"
    r"(?:(?:dime|muestra|lista) (?:los )?)?temporizadores(?: activos)?)"
)
CANCEL_TIMER = re.compile(
    r"(?:cancela(?:r|me)?|elimina(?:r)?|deten|para|quita) (?:el |un )?temporizador(?: (?:numero )?(.+))?"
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
    if words == "tres cuartos de hora":
        return 2700

    extra = 0
    for suffix, extra_seconds in (
        (" minuto y medio", 30),
        (" hora y media", 1800),
        (" hora y cuarto", 900),
    ):
        if words.endswith(suffix):
            words = words.removesuffix(suffix) + suffix.split(" y ")[0]
            extra = extra_seconds
            break
    total = Fraction(extra)
    units: set[str] = set()
    offset = 0
    for part in DURATION_PART.finditer(words):
        name = part[2]
        unit = UNIT_NAMES.get(name, name.removesuffix("s"))
        whole, comma, fraction = part[1].partition(" coma ")
        amount = Fraction(number_value(whole))
        if comma and amount >= 0:
            fraction_digits = fraction
            if not fraction.isdecimal():
                values = [number_value(word) for word in fraction.split()]
                if all(0 <= value <= 9 for value in values):
                    fraction_digits = "".join(map(str, values))
                else:
                    fraction_digits = str(number_value(fraction))
            if not fraction_digits.isdecimal():
                return 0
            amount += Fraction(int(fraction_digits), 10 ** len(fraction_digits))
        if part.start() != offset or unit in units or amount < 0:
            return 0
        units.add(unit)
        total += amount * UNIT_SECONDS[unit]
        offset = part.end()
    return int(total) if offset == len(words) and total.denominator == 1 else 0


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
