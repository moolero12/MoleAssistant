"""Select bounded calendar operations from Spanish requests."""

import re

from .contracts import Intent

CREATE = re.compile(
    r"(?:(?:me )?(?:puedes|podrias) )?"
    r"(?:agenda(?:r)?|programa(?:r)?|apunta(?:r|me)?|anota(?:r|me)?|"
    r"crea(?:r)?|anade|anadir|agrega|agregar|pon(?:me|er)?) "
)
QUERY = re.compile(
    r"(?:que (?:(?:reuniones|eventos|citas) )?(?:tengo|hay)|(?:dime|muestra|consulta|lee|revisa)|"
    r"(?:tengo|hay) (?:alguna|algun|algo)|mis|mi) "
)
EVENT = re.compile(r"\b(?:calendario|agenda|eventos?|reunion(?:es)?|citas?)\b")
CANCEL_EVENT = re.compile(
    r"(?:(?:me )?(?:puedes|podrias) )?"
    r"(?:cancela(?:r)?|borra(?:r)?|elimina(?:r)?|quita(?:r)?|anula(?:r)?) "
)
DATE = re.compile(
    r"\b(?:hoy|manana|lunes|martes|miercoles|jueves|viernes|sabado|domingo|semana|mes)\b"
)


def calendar_intent(normalized: str, original: str) -> Intent | None:
    if CANCEL_EVENT.match(normalized) and (
        EVENT.search(normalized) or DATE.search(normalized)
    ):
        return Intent("prepare_calendar_cancellation", {"text": original.strip()})
    if normalized.startswith("agenda ") or (
        CREATE.match(normalized)
        and (EVENT.search(normalized) or DATE.search(normalized))
    ):
        return Intent("prepare_calendar_event", {"text": original.strip()})
    if QUERY.match(normalized) and (
        EVENT.search(normalized) or DATE.search(normalized)
    ):
        return Intent("list_calendar_events", {"text": original.strip()})
    return None
