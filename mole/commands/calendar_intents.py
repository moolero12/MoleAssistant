"""Select bounded calendar operations from Spanish requests."""

import re

from .contracts import Intent

CREATE = re.compile(
    r"(?:(?:me )?(?:puedes|podrias) )?"
    r"(?:agenda(?:r|me|s)?|programa(?:r|me|s)?|apunta(?:r|me)?|anota(?:r|me)?|"
    r"crea(?:r|me|s)?|anade(?:me|s)?|anadir|agrega(?:r|me|s)?|pon(?:me|er|es|gas)?|"
    r"mete(?:r|me|s)?|organiz(?:a|ar|ame)) "
)
QUERY = re.compile(
    r"(?:que (?:(?:reuniones|eventos|citas|planes) )?(?:tengo|hay)|(?:dime|muestra(?:me)?|consulta|lee|revisa|"
    r"mira(?:me)?|ensena(?:me)?|comprueba)|"
    r"(?:tengo|hay) (?:alguna|algun|algo)|mis|mi) "
)
EVENT = re.compile(r"\b(?:calendario|agenda|eventos?|reunion(?:es)?|citas?)\b")
CANCEL_EVENT = re.compile(
    r"(?:(?:me )?(?:puedes|podrias) )?"
    r"(?:cancela(?:r|me|s)?|borra(?:r|me)?|elimina(?:r|me)?|quita(?:r|me)?|anula(?:r|me)?) "
)
DATE = re.compile(
    r"\b(?:hoy|manana|lunes|martes|miercoles|jueves|viernes|sabado|domingo|semana|mes)\b"
)
PERSONAL_AGENDA = re.compile(
    r"(?:(?:dime|mira) )?(?:que (?:tengo|hay)|(?:tengo|hay) (?:algun[ao]?|algo)) "
)
SCHEDULE_VERB = re.compile(r"(?:agenda|programa|apunta|anota)\w* ")
NON_CALENDAR = re.compile(
    r"\b(?:temporizador(?:es)?|recordatorios?|alarmas?|cuenta atras)\b"
)


def calendar_intent(normalized: str, original: str) -> Intent | None:
    if re.fullmatch(
        r"(?:hoy|manana|pasado manana) que (?:(?:eventos|citas|reuniones|planes) )?"
        r"(?:tengo|hay)(?: en (?:mi |el |la |google )?(?:calendario|calendar|agenda))?",
        normalized,
    ):
        return Intent("list_calendar_events", {"text": original.strip()})
    if NON_CALENDAR.search(normalized) and not EVENT.search(normalized):
        return None
    has_event = EVENT.search(normalized) is not None
    has_date = DATE.search(normalized) is not None
    if CANCEL_EVENT.match(normalized) and (
        has_event or (has_date and re.search(r"\blo de\b", normalized))
    ):
        return Intent("prepare_calendar_cancellation", {"text": original.strip()})
    if normalized.startswith("agenda ") or (
        CREATE.match(normalized)
        and (has_event or (has_date and SCHEDULE_VERB.match(normalized)))
    ):
        return Intent("prepare_calendar_event", {"text": original.strip()})
    if QUERY.match(normalized) and (
        has_event or (has_date and PERSONAL_AGENDA.match(normalized))
    ):
        return Intent("list_calendar_events", {"text": original.strip()})
    return None
