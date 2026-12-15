"""Session-local countdowns shared by the command worker and the desktop."""

from collections.abc import Callable
from dataclasses import dataclass
from math import ceil
from threading import Lock
from time import monotonic

MAX_TIMERS = 3
MAX_TIMER_SECONDS = 24 * 60 * 60


@dataclass(frozen=True)
class Timer:
    number: int
    deadline: float

    def remaining(self, now: float) -> int:
        return max(0, ceil(self.deadline - now))


def countdown(seconds: int) -> str:
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    if hours:
        return f"{hours:02}:{minutes:02}:{seconds:02}"
    return f"{minutes:02}:{seconds:02}"


def duration_text(seconds: int) -> str:
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    parts = [
        f"{amount} {unit}{'s' if amount != 1 else ''}"
        for amount, unit in ((hours, "hora"), (minutes, "minuto"), (seconds, "segundo"))
        if amount
    ]
    return " y ".join(parts) or "0 segundos"


class Timers:
    def __init__(self, clock: Callable[[], float] = monotonic) -> None:
        self._clock = clock
        self._lock = Lock()
        self._timers: dict[int, Timer] = {}
        self._next = 1

    def start(self, seconds: int) -> int | None:
        if not 1 <= seconds <= MAX_TIMER_SECONDS:
            raise ValueError("Invalid timer duration")
        with self._lock:
            now = self._clock()
            if (
                sum(timer.deadline > now for timer in self._timers.values())
                >= MAX_TIMERS
            ):
                return None
            number = self._next
            self._next += 1
            self._timers[number] = Timer(number, now + seconds)
            return number

    def cancel(self, number: int) -> bool:
        with self._lock:
            timer = self._timers.get(number)
            if timer is None or timer.deadline <= self._clock():
                return False
            del self._timers[number]
            return True

    def active(self) -> tuple[tuple[int, int], ...]:
        with self._lock:
            return self._active_at(self._clock())

    def poll(self) -> tuple[tuple[tuple[int, int], ...], tuple[int, ...]]:
        with self._lock:
            now = self._clock()
            expired = tuple(
                number
                for number, timer in self._timers.items()
                if timer.deadline <= now
            )
            for number in expired:
                del self._timers[number]
            # Only the desktop poll consumes expiry events, even if a command queries first.
            return self._active_at(now), expired

    def _active_at(self, now: float) -> tuple[tuple[int, int], ...]:
        return tuple(
            (number, timer.remaining(now))
            for number, timer in self._timers.items()
            if timer.deadline > now
        )
