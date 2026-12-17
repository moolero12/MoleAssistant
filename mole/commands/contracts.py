"""Validated command arguments and the operating-system boundary."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from ..timers import MAX_TIMER_SECONDS

App = Literal["browser", "calculator", "counter_strike", "vscode"]
Direction = Literal["up", "down"]
Status = Literal[
    "ok", "unknown", "invalid", "denied", "confirm", "clarify", "cancelled", "error"
]


class Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class OpenApp(Arguments):
    app: App


class Volume(Arguments):
    direction: Direction


class Mute(Arguments):
    muted: bool


class StartTimer(Arguments):
    seconds: int = Field(ge=1, le=MAX_TIMER_SECONDS)


class TimerTarget(Arguments):
    number: int | None = Field(default=None, ge=1)


class NotesSummary(Arguments):
    ruta: Literal["openclaw", "groq_directo", "notas_locales"]
    resumen: str
    fuentes: list[str]


class NotesError(Exception):
    """An expected remote notes failure safe to display."""


class Notes(Protocol):
    def summarize(self) -> NotesSummary: ...


class ResearchQuery(Arguments):
    query: str = Field(min_length=3, max_length=256)


class ResearchSource(Arguments):
    title: str = Field(min_length=1, max_length=180, pattern=r"^[^\r\n]+$")
    url: str = Field(max_length=1500, pattern=r"^https?://[^\s<>\\]+$")


class ResearchAnswer(Arguments):
    text: str = Field(min_length=1, max_length=4000)
    sources: list[ResearchSource] = Field(min_length=1, max_length=5)


class ResearchError(Exception):
    """A safe, user-facing research adapter failure."""


class Research(Protocol):
    def investigate(self, query: str) -> ResearchAnswer: ...


class CalendarError(Exception):
    """A safe, user-facing calendar adapter failure."""


class Calendar(Protocol):
    def prepare(
        self, text: str, *, create: bool, answers: list[ClarificationAnswer]
    ) -> CalendarAnswer: ...

    def prepare_cancel(
        self, text: str, *, answers: list[ClarificationAnswer]
    ) -> CalendarAnswer: ...

    def confirm(self, draft: str) -> str: ...


MAX_CLARIFICATIONS = 3


class ClarificationAnswer(Arguments):
    question: str = Field(min_length=1, max_length=240)
    answer: str = Field(min_length=1, max_length=256)


class CalendarAnswer(Arguments):
    text: str = Field(min_length=1, max_length=4000)
    draft: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    clarify: bool = False


class FollowUpAnswers(Arguments):
    answers: list[ClarificationAnswer] = Field(
        default_factory=list, max_length=MAX_CLARIFICATIONS
    )


class CalendarRequest(FollowUpAnswers):
    text: str = Field(min_length=1, max_length=256)


class CalendarConfirmation(Arguments):
    draft: str = Field(pattern=r"^[a-f0-9]{32}$")


@dataclass(frozen=True)
class Intent:
    name: str
    arguments: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class Reply:
    text: str
    clip: str | None
    status: Status = "ok"
    close: bool = False
    speech_text: str | None = None
    follow_up: Intent | None = None


class DesktopError(Exception):
    """An expected platform failure safe to display to the user."""

    def __init__(self, text: str, clip: str) -> None:
        super().__init__(text)
        self.reply = Reply(text, clip, "error")


class Desktop(Protocol):
    def open_app(self, app: App) -> None: ...

    def change_volume(self, direction: Direction) -> bool:
        """Return whether the volume changed."""
        ...

    def set_mute(self, muted: bool) -> None: ...
