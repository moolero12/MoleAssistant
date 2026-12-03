"""Device-independent coordination for a single voice capture."""

from collections.abc import Callable
from dataclasses import dataclass
from threading import Event

MAX_RECORDING_SECONDS = 15


class VoiceError(Exception):
    """A voice operation failed in a way the user can act on."""


@dataclass(frozen=True)
class SpokenReply:
    """Local presentation after an optional post-transcription action."""

    text: str
    close: bool = False


def voice_turn(
    record: Callable[[Event], bytes],
    transcribe: Callable[[bytes], str],
    release: Event,
    cancel: Event,
    cue: Callable[[], None] | None = None,
) -> str | None:
    """Return None if cancelled, an empty string if no speech was detected."""
    if cancel.is_set() or release.is_set():
        return None
    wav = record(release)
    if cancel.is_set():
        return None
    if not wav:
        return ""
    # Recording owns and closes its stream before anything can play.
    if cue is not None:
        cue()
    if cancel.is_set():
        return None
    text = transcribe(wav)
    return None if cancel.is_set() else text
