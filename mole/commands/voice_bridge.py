"""Play existing Spanish replies after a local command has completed."""

from collections.abc import Callable
from pathlib import Path

from ..assets import bank_asset
from ..local_audio import play_wav
from ..voice import SpokenReply, VoiceError
from .engine import CommandSession


def voice_responder(
    session: CommandSession, audio_root: Path, output_device: int | None
) -> Callable[[str], SpokenReply]:
    def respond(transcript: str) -> SpokenReply:
        reply = session.handle(transcript)
        text = reply.text
        if reply.status == "confirm":
            text += " Di «sí» para confirmar o «cancela»."
        if reply.clip is not None:
            try:
                play_wav(bank_asset(audio_root, "voice", reply.clip), output_device)
            except (VoiceError, OSError):
                # Playback failure must not undo or retry an already executed effect.
                text += " Audio de respuesta no disponible."
        return SpokenReply(text, reply.close)

    return respond
