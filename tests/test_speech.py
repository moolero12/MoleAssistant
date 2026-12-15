from pathlib import Path
from unittest.mock import Mock, call

import pytest

from mole.commands.contracts import Reply
from mole.commands.speech import MAX_SEGMENT, FastApiSpeech, speech_segments
from mole.commands.voice_bridge import present_reply, voice_responder
from mole.voice import VoiceError


def test_speech_segments_keep_words_and_remove_markdown() -> None:
    long = " ".join(["calendario"] * 30)
    parts = list(speech_segments(f"**Hola.**\n- {long}\n- Otra pregunta."))
    assert parts[0] == "Hola."
    assert parts[-1] == "Otra pregunta."
    assert all(len(part) <= MAX_SEGMENT for part in parts)
    assert " ".join(parts[1:-1]) == long


def test_local_clip_has_priority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clip = tmp_path / "reply.wav"
    monkeypatch.setattr(
        "mole.commands.voice_bridge.bank_asset", Mock(return_value=clip)
    )
    play = Mock()
    speech = Mock()
    monkeypatch.setattr("mole.commands.voice_bridge.play_wav", play)

    result = present_reply(Reply("Hola", "greeting.hello"), tmp_path, 3, speech)

    assert result.text == "Hola"
    play.assert_called_once_with(clip, 3)
    speech.assert_not_called()


def test_dynamic_reply_shows_text_first_and_plays_each_segment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    actions = Mock()
    actions.speech.return_value = [b"first", b"second"]
    monkeypatch.setattr(
        "mole.commands.voice_bridge.bank_asset", lambda *args: Path(args[-1])
    )
    monkeypatch.setattr("mole.commands.voice_bridge.play_wav", actions.clip)
    monkeypatch.setattr("mole.commands.voice_bridge.play_wav_bytes", actions.wav)

    result = present_reply(
        Reply("Resumen · OpenClaw\nFuentes: notas.md", None, speech_text="Contenido"),
        tmp_path,
        3,
        actions.speech,
        actions.report,
    )

    assert result.text.endswith("notas.md")
    assert actions.mock_calls == [
        call.report(result.text),
        call.clip(Path("processing.wait"), 3),
        call.speech("Contenido"),
        call.wav(b"first", 3),
        call.wav(b"second", 3),
    ]


def test_speech_failure_preserves_the_result_and_close_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths: list[str] = []

    def asset(_root: Path, _bank: str, clip: str) -> Path:
        paths.append(clip)
        if clip == "missing":
            raise VoiceError("Missing local clip")
        return tmp_path / f"{clip}.wav"

    monkeypatch.setattr("mole.commands.voice_bridge.bank_asset", asset)
    monkeypatch.setattr("mole.commands.voice_bridge.play_wav", Mock())
    speech = Mock(side_effect=VoiceError("Timeout"))

    result = present_reply(
        Reply("Hasta luego", "missing", close=True), tmp_path, None, speech
    )

    assert (
        result.close and result.text == "Hasta luego Audio de respuesta no disponible."
    )
    assert paths == ["missing", "processing.wait", "error.playback"]
    speech.assert_called_once_with("Hasta luego")


def test_empty_capture_speaks_from_the_bank_without_routing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = Mock()
    bank = Mock(return_value=tmp_path / "reply.wav")
    monkeypatch.setattr("mole.commands.voice_bridge.bank_asset", bank)
    monkeypatch.setattr("mole.commands.voice_bridge.play_wav", Mock())
    speech = Mock()

    assert (
        voice_responder(session, tmp_path, None, speech)("").text
        == "No he detectado voz."
    )

    session.handle.assert_not_called()
    speech.assert_not_called()
    bank.assert_called_once_with(tmp_path, "voice", "recognition.no_speech")


def test_http_timeout_is_reported_as_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http = Mock()
    http.open.side_effect = TimeoutError
    monkeypatch.setattr("mole.commands.speech.build_opener", Mock(return_value=http))

    with pytest.raises(VoiceError, match="generar la voz"):
        list(FastApiSpeech("test-token")("Hola."))
