"""Prepare display text for natural Spanish speech."""

import re
from datetime import date

from ..chat_markdown import markdown_runs

DATE = re.compile(r"(?<![\w/])(\d{1,2})/(\d{1,2})/(\d{4})(?![\w/])")
TIME = re.compile(
    r"(?<![\w:])(?:((?:a )?las?)[ \t]+)?"
    r"([01]?[0-9]|2[0-3])[ \t]*:[ \t]*([0-5][0-9])"
    r"(?!\w|[ \t]*:[ \t]*[0-9])"
    r"(?:[ \t]+(de la (?:madrugada|mañana|tarde|noche)|del mediodía))?"
    r"([ \t]*:[ \t]*)?",
    re.IGNORECASE,
)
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
    prefix, raw_hour, raw_minute, period, label_separator = match.groups()
    hour, minute = int(raw_hour), int(raw_minute)
    spoken_hour = hour % 12 or 12
    if prefix:
        article = "la" if spoken_hour == 1 else "las"
        normalized = (
            f"a {article} " if prefix.lower().startswith("a ") else f"{article} "
        )
        prefix = normalized.capitalize() if prefix[0].isupper() else normalized
    hour_text = "una" if spoken_hour == 1 else _small_number(spoken_hour)
    if minute:
        minute_text = {15: "cuarto", 30: "media"}.get(minute) or _small_number(minute)
        hour_text += f" y {minute_text}"
    # Keep clock times exact but use a twelve-hour expression in the narration.
    if period is None:
        if hour == 0 or hour >= 21:
            period = "de la noche"
        elif hour == 12 and minute == 0:
            period = "del mediodía"
        elif hour >= 12:
            period = "de la tarde"
    if period:
        hour_text += f" {period}"
    # A colon after the minutes separates the time from its label in a list.
    return (prefix or "") + hour_text + (". " if label_separator else "")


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
