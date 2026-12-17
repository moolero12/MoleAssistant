"""Device-independent coordination for a single voice capture."""

from collections.abc import Callable
from dataclasses import dataclass
from threading import Event
from typing import Protocol

from .telemetry import Outcome, Phase, finish_as, phase

MAX_RECORDING_SECONDS = 15
StreamPlayback = Callable[[Event, Callable[[], None]], None]


class VoiceError(Exception):
    """A voice operation failed in a way the user can act on."""


@dataclass(frozen=True)
class SpokenReply:
    """Local presentation after an optional post-transcription action."""

    text: str
    close: bool = False
    stream: StreamPlayback | None = None
    confirmation: bool = False
    approval_required: bool = False
    traceparent: str | None = None


class VoiceResponder(Protocol):
    def __call__(
        self, transcript: str, report: Callable[[str], None] | None = None
    ) -> SpokenReply: ...


def voice_turn(
    record: Callable[[Event], bytes],
    transcribe: Callable[[bytes], str],
    release: Event,
    cancel: Event,
    cue: Callable[[], None] | None = None,
) -> str | None:
    """Return None if cancelled, an empty string if no speech was detected."""
    if cancel.is_set() or release.is_set():
        finish_as(Outcome.CANCELLED)
        return None
    with phase(Phase.CAPTURE) as capture:
        wav = record(release)
        if cancel.is_set():
            capture.outcome = Outcome.CANCELLED
        elif not wav:
            capture.outcome = Outcome.NO_SPEECH
    if cancel.is_set():
        finish_as(Outcome.CANCELLED)
        return None
    if not wav:
        finish_as(Outcome.NO_SPEECH)
        return ""
    # Recording owns and closes its stream before anything can play.
    if cue is not None:
        with phase(Phase.CUE):
            cue()
    if cancel.is_set():
        finish_as(Outcome.CANCELLED)
        return None
    with phase(Phase.TRANSCRIPTION) as recognition:
        text = transcribe(wav)
        if cancel.is_set():
            recognition.outcome = Outcome.CANCELLED
        elif not text:
            recognition.outcome = Outcome.NO_SPEECH
    finish_as(recognition.outcome)
    return None if recognition.outcome == Outcome.CANCELLED else text
