"""Prepare display text for natural Spanish speech."""

import re
from datetime import date

from ..chat_markdown import markdown_runs

DATE = re.compile(r"(?<![\w/])(\d{1,2})/(\d{1,2})/(\d{4})(?![\w/])")
TIME = re.compile(r"(?<![\w:])(?:(a las?) )?([01]?\d|2[0-3]):([0-5]\d)(?![\w:])")
MONTHS = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)
SMALL_NUMBERS = (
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
    "dieciséis",
    "diecisiete",
    "dieciocho",
    "diecinueve",
    "veinte",
    "veintiuno",
    "veintidós",
    "veintitrés",
    "veinticuatro",
    "veinticinco",
    "veintiséis",
    "veintisiete",
    "veintiocho",
    "veintinueve",
)
TENS = ("treinta", "cuarenta", "cincuenta", "sesenta", "setenta", "ochenta", "noventa")


def _small_number(value: int) -> str:
    if value < len(SMALL_NUMBERS):
        return SMALL_NUMBERS[value]
    tens, units = divmod(value, 10)
    decade = TENS[tens - 3]
    return f"{decade} y {SMALL_NUMBERS[units]}" if units else decade


def _date(match: re.Match[str]) -> str:
    day, month, year = map(int, match.groups())
    try:
        value = date(year, month, day)
    except ValueError:
        return match[0]
    # Spell out the current century, which includes the calendar's usual dates.
    year_text = str(value.year)
    if 2000 <= value.year < 2100:
        remainder = value.year - 2000
        year_text = f"dos mil {_small_number(remainder)}" if remainder else "dos mil"
    return f"{_small_number(day)} de {MONTHS[month - 1]} de {year_text}"


def _time(match: re.Match[str]) -> str:
    prefix, raw_hour, raw_minute = match.groups()
    hour, minute = int(raw_hour), int(raw_minute)
    if prefix:
        prefix = "a la " if hour == 1 else "a las "
    hour_text = {0: "doce", 1: "una", 21: "veintiuna"}.get(hour) or _small_number(hour)
    if minute:
        minute_text = {15: "cuarto", 30: "media"}.get(minute) or _small_number(minute)
        hour_text += f" y {minute_text}"
    if hour == 0:
        hour_text += " de la noche"
    return (prefix or "") + hour_text


def speech_text(text: str) -> str:
    # Reuse the display parser for labels and structure, then add spoken pauses.
    plain = "".join(
        (". " if "table" in run.styles else "\n")
        if "separator" in run.styles
        else run.text
        for run in markdown_runs(text)
        if run.styles != ("list",)
    )
    plain = TIME.sub(_time, DATE.sub(_date, plain))
    plain = re.sub(r"\s+[·•]\s+", ". ", plain)
    plain = re.sub(r"\b(\w[\w-]*)\.md\b", r"\1 punto eme de", plain)
    plain = re.sub(r"\bVPS\b", "uve pe ese", plain)
    lines = (line.strip() for line in plain.splitlines())
    return "\n".join(
        line if line.endswith((".", "!", "?", "…", ":")) else f"{line}."
        for line in lines
        if line
    )
