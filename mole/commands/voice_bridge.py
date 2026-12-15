"""Play existing Spanish replies after a local command has completed."""

from collections.abc import Callable, Iterable
from pathlib import Path

from ..assets import bank_asset
from ..local_audio import play_wav, play_wav_bytes
from ..telemetry import Outcome, Phase, phase
from ..voice import SpokenReply, VoiceError, VoiceResponder
from .contracts import Reply
from .engine import CommandSession

Speech = Callable[[str], Iterable[bytes]]


def voice_responder(
    session: CommandSession,
    audio_root: Path,
    output_device: int | None,
    speech: Speech | None = None,
) -> VoiceResponder:
    def respond(
        transcript: str, report: Callable[[str], None] | None = None
    ) -> SpokenReply:
        # An empty capture has a local reply and never enters command routing.
        reply = (
            session.handle(transcript)
            if transcript.strip()
            else Reply("No he detectado voz.", "recognition.no_speech")
        )
        return present_reply(reply, audio_root, output_device, speech, report)

    return respond


def present_reply(
    reply: Reply,
    audio_root: Path,
    output_device: int | None,
    speech: Speech | None = None,
    report: Callable[[str], None] | None = None,
) -> SpokenReply:
    text = reply.text
    if reply.status == "confirm":
        text += " Di «sí» para confirmar o «cancela»."
    if report is not None:
        report(text)

    def local(clip: str) -> bool:
        with phase(Phase.PLAYBACK) as playback:
            try:
                play_wav(bank_asset(audio_root, "voice", clip), output_device)
            except (VoiceError, OSError):
                playback.outcome = Outcome.ERROR
                return False
            return True

    if reply.clip is not None and local(reply.clip):
        return SpokenReply(text, reply.close)
    if speech is not None and (reply.speech_text or text).strip():
        local("processing.wait")
        try:
            for data in speech(reply.speech_text or text):
                with phase(Phase.PLAYBACK) as playback:
                    try:
                        play_wav_bytes(data, output_device)
                    except VoiceError:
                        playback.outcome = Outcome.ERROR
                        raise
            return SpokenReply(text, reply.close)
        except VoiceError:
            # Keep the completed effect and its written result even if speech fails.
            local("error.playback")
    if speech is not None or reply.clip is not None:
        text += " Audio de respuesta no disponible."
    return SpokenReply(text, reply.close)
