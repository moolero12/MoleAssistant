"""Prepare Spanish replies for automatic or on-demand playback."""

from collections.abc import Callable
from pathlib import Path
from threading import Event

from ..assets import bank_asset
from ..local_audio import play_wav, play_wav_bytes
from ..telemetry import Outcome, Phase, phase
from ..voice import SpokenReply, VoiceError, VoiceResponder
from .contracts import Reply
from .engine import CommandSession

Speech = Callable[[str], bytes]
StreamingSpeech = Callable[[str, int | None, Event, Callable[[], None]], None]


def _play_clip(audio_root: Path, clip: str, output_device: int | None) -> bool:
    with phase(Phase.PLAYBACK) as playback:
        try:
            play_wav(bank_asset(audio_root, "voice", clip), output_device)
        except (VoiceError, OSError):
            playback.outcome = Outcome.ERROR
            return False
        return True


def voice_responder(
    session: CommandSession,
    audio_root: Path,
    output_device: int | None,
    speech: Speech | None = None,
    *,
    defer_playback: bool = False,
    stream: StreamingSpeech | None = None,
) -> VoiceResponder:
    def respond(
        transcript: str, report: Callable[[str], None] | None = None
    ) -> SpokenReply:
        announced = False

        def announce_wait() -> None:
            nonlocal announced
            announced = _play_clip(audio_root, "processing.wait", output_device)

        # An empty capture has a local reply and never enters command routing.
        reply = (
            session.handle(
                transcript,
                on_wait=announce_wait
                if speech is not None or stream is not None
                else None,
            )
            if transcript.strip()
            else Reply("No he detectado voz.", "recognition.no_speech")
        )
        return present_reply(
            reply,
            audio_root,
            output_device,
            speech,
            report,
            announced=announced,
            defer_playback=defer_playback,
            stream=stream,
        )

    return respond


def present_reply(
    reply: Reply,
    audio_root: Path,
    output_device: int | None,
    speech: Speech | None = None,
    report: Callable[[str], None] | None = None,
    *,
    announced: bool = False,
    defer_playback: bool = False,
    stream: StreamingSpeech | None = None,
) -> SpokenReply:
    text = reply.text
    if reply.status == "confirm":
        text += " Di «sí» para confirmar o «cancela»."
    if report is not None:
        report(text)

    if defer_playback:
        # Hand narration to the GUI after it publishes the text and closes capture.
        if reply.clip is not None:
            try:
                path = bank_asset(audio_root, "voice", reply.clip)
                return SpokenReply(
                    text,
                    reply.close,
                    stream=lambda stop, ready: play_wav(
                        path, output_device, stop=stop, ready=ready
                    ),
                )
            except VoiceError:
                pass
        narration = reply.speech_text or text
        if stream is not None and narration.strip():
            # The GUI publishes the result before opening the PCM stream.
            return SpokenReply(
                text,
                reply.close,
                stream=lambda stop, ready: stream(
                    narration, output_device, stop, ready
                ),
            )
        if speech is not None and narration.strip():
            if not announced:
                _play_clip(audio_root, "processing.wait", output_device)
            try:
                data = speech(reply.speech_text or text)
                return SpokenReply(
                    text,
                    reply.close,
                    stream=lambda stop, ready: play_wav_bytes(
                        data, output_device, stop=stop, ready=ready
                    ),
                )
            except VoiceError:
                pass
        return SpokenReply(text, reply.close)

    if reply.clip is not None and _play_clip(audio_root, reply.clip, output_device):
        return SpokenReply(text, reply.close)
    if speech is not None and (reply.speech_text or text).strip():
        if not announced:
            _play_clip(audio_root, "processing.wait", output_device)
        try:
            data = speech(reply.speech_text or text)
            with phase(Phase.PLAYBACK) as playback:
                try:
                    play_wav_bytes(data, output_device)
                except VoiceError:
                    playback.outcome = Outcome.ERROR
                    raise
            return SpokenReply(text, reply.close)
        except VoiceError:
            # Keep the completed effect and its written result even if speech fails.
            _play_clip(audio_root, "error.playback", output_device)
    if speech is not None or reply.clip is not None:
        text += " Audio de respuesta no disponible."
    return SpokenReply(text, reply.close)
