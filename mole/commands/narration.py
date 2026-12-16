"""Prepare display text for natural Spanish speech."""

import re
from collections.abc import Iterator
from datetime import date
from itertools import groupby

from ..chat_markdown import Run, markdown_runs

DATE = re.compile(r"(?<![\w/])(\d{1,2})/(\d{1,2})/(\d{4})(?![\w/])")
TIME = re.compile(
    r"(?<![\w:])(?:((?:a )?las?)[ \t]+)?"
    r"([01]?[0-9]|2[0-3])[ \t]*:[ \t]*([0-5][0-9])"
    r"(?!\w|[ \t]*:[ \t]*[0-9])"
    r"(?:[ \t]+(de la (?:madrugada|mañana|tarde|noche)|del mediodía))?"
    r"([ \t]*:[ \t]*)?",
    re.IGNORECASE,
)
QUANTITY = re.compile(
    r"(?<![\w.,−+-])([−+-]?(?:[1-9][0-9]{0,2}(?:\.[0-9]{3}){1,2}|[0-9]{1,9})"
    r"(?:[,.][0-9]{1,3})?)[ \t]*(%|€|kg|km|GB|MB|°C)(?!\w)"
)
BARE_NUMBER = re.compile(
    r"(?<![\w/.,:+-])([−+-]?)([0-9]{1,9}(?:[.,][0-9]{1,9}){0,3})(?![\w/]|[.,:][0-9])"
)
WEB_LINK = re.compile(
    r"https?://([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)"
    r"(?::[0-9]+)?(?:[/?#][^\s<>()]*)?"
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
NAMED_DATE = re.compile(
    rf"(?<![\w/])([0-9]{{1,2}}) de ({'|'.join(MONTHS)})\b"
    r"(?: (de|del) ([0-9]{4})\b)?",
    re.IGNORECASE,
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
HUNDREDS = (
    "ciento",
    "doscientos",
    "trescientos",
    "cuatrocientos",
    "quinientos",
    "seiscientos",
    "setecientos",
    "ochocientos",
    "novecientos",
)
UNITS = {
    "€": ("euro", "euros"),
    "kg": ("kilogramo", "kilogramos"),
    "km": ("kilómetro", "kilómetros"),
    "GB": ("gigabyte", "gigabytes"),
    "MB": ("megabyte", "megabytes"),
    "°C": ("grado Celsius", "grados Celsius"),
}


def _small_number(value: int) -> str:
    if value < len(SMALL_NUMBERS):
        return SMALL_NUMBERS[value]
    tens, units = divmod(value, 10)
    decade = TENS[tens - 3]
    return f"{decade} y {SMALL_NUMBERS[units]}" if units else decade


def _before_unit(words: str) -> str:
    if words.endswith("veintiuno"):
        return words.removesuffix("veintiuno") + "veintiún"
    return words.removesuffix("uno") + "un" if words.endswith("uno") else words


def _number(value: int) -> str:
    if value < 100:
        return _small_number(value)
    if value == 100:
        return "cien"
    if value < 1000:
        hundreds, remainder = divmod(value, 100)
        name = HUNDREDS[hundreds - 1]
    elif value < 1_000_000:
        thousands, remainder = divmod(value, 1000)
        name = "mil" if thousands == 1 else f"{_before_unit(_number(thousands))} mil"
    else:
        millions, remainder = divmod(value, 1_000_000)
        name = (
            "un millón"
            if millions == 1
            else f"{_before_unit(_number(millions))} millones"
        )
    return f"{name} {_number(remainder)}" if remainder else name


def _quantity(match: re.Match[str]) -> str:
    digits, unit = match.groups()
    sign = {"-": "menos ", "−": "menos ", "+": "más "}.get(digits[0], "")
    digits = digits.lstrip("−+-")
    integer, sep, decimals = digits.partition(",")
    if not sep and "." in integer:
        whole, fraction = integer.rsplit(".", 1)
        if len(fraction) != 3 or whole == "0":
            integer, decimals = whole, fraction
    value = int(integer.replace(".", ""))
    words = _number(value)
    if unit == "€" and len(decimals) <= 2:
        cents = int(decimals.ljust(2, "0"))
        euros = f"{_before_unit(words)} {'euro' if value == 1 else 'euros'}"
        cent_word = "céntimo" if cents == 1 else "céntimos"
        cent_amount = f"{_before_unit(_number(cents))} {cent_word}"
        if cents:
            return sign + (f"{euros} con {cent_amount}" if value else cent_amount)
        return sign + euros
    if decimals:
        fraction_words = (
            " ".join(_small_number(int(digit)) for digit in decimals)
            if decimals.startswith("0")
            else _number(int(decimals))
        )
        words += f" coma {fraction_words}"
    if unit == "%":
        return f"{sign}{words} por ciento"
    singular, plural = UNITS[unit]
    return f"{sign}{_before_unit(words)} {singular if value == 1 and not decimals else plural}"


def _date(match: re.Match[str]) -> str:
    day, month, year = map(int, match.groups())
    try:
        value = date(year, month, day)
    except ValueError:
        return match[0]
    return f"{_small_number(day)} de {MONTHS[month - 1]} de {_number(value.year)}"


def _named_date(match: re.Match[str]) -> str:
    raw_day, named_month, connector, raw_year = match.groups()
    day, month = int(raw_day), named_month.lower()
    try:
        # A missing year should still allow 29 February in a recurring date.
        value = date(int(raw_year) if raw_year else 2000, MONTHS.index(month) + 1, day)
    except ValueError:
        return match[0]
    spoken = f"{_small_number(day)} de {month}"
    if raw_year:
        spoken += f" {connector.lower()} {_number(value.year)}"
    return spoken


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


def _table_text(runs: Iterator[Run]) -> str:
    rows: list[list[str]] = []
    cells = [""]
    for run in runs:
        if run.text == "\n":
            rows.append([cell.strip() for cell in cells])
            cells = [""]
        elif "separator" in run.styles:
            cells.append("")
        else:
            cells[-1] += run.text
    if len(rows) < 2:
        return " ".join(rows[0] if rows else cells)
    headings, *body = rows
    # Repeat column labels so a row makes sense without looking at the table.
    return (
        "\n".join(
            ". ".join(
                f"{heading.rstrip(':')}: {value}" if heading else value
                for heading, value in zip(headings, row, strict=False)
                if value
            )
            for row in body
        )
        + "\n"
    )


def _web_link(match: re.Match[str]) -> str:
    host = match[1].replace(".", " punto ")
    trailing = match[0][len(match[0].rstrip(".,;:!?")) :]
    return host + trailing


def _spoken_digits(digits: str) -> str:
    if digits.startswith("0") and len(digits) > 1:
        return " ".join(_small_number(int(digit)) for digit in digits)
    return _number(int(digits))


def _bare_number(match: re.Match[str]) -> str:
    sign, digits = match.groups()
    prefix = {"-": "menos ", "−": "menos ", "+": "más "}.get(sign, "")
    # Dotted versions and explicit decimals retain every component.
    words = {".": "punto", ",": "coma"}
    return prefix + " ".join(
        words[part] if part in words else _spoken_digits(part)
        for part in re.split(r"([.,])", digits)
    )


def speech_text(text: str) -> str:
    # Reuse the display parser for labels and structure, then add spoken pauses.
    plain = "".join(
        _table_text(runs)
        if table
        else "".join(
            "\n" if "separator" in run.styles else run.text
            for run in runs
            if run.styles != ("list",)
        )
        for table, runs in groupby(
            markdown_runs(text), lambda run: "table" in run.styles
        )
    )
    plain = WEB_LINK.sub(_web_link, plain)
    plain = NAMED_DATE.sub(_named_date, plain)
    plain = TIME.sub(_time, DATE.sub(_date, plain))
    plain = QUANTITY.sub(_quantity, plain)
    plain = BARE_NUMBER.sub(_bare_number, plain)
    plain = re.sub(r"\s+[·•]\s+", ". ", plain)
    plain = re.sub(r"\b(\w[\w-]*)\.md\b", r"\1 punto eme de", plain)
    plain = re.sub(r"\bVPS\b", "uve pe ese", plain)
    paragraphs = (
        (line.strip().rstrip(":") for line in block.splitlines())
        for block in re.split(r"\n{2,}", plain.strip())
    )
    return "\n\n".join(
        "\n".join(
            line if line.endswith((".", "!", "?", "…")) else f"{line}."
            for line in lines
            if line
        )
        for lines in paragraphs
    )
