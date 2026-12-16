import json
import wave
from contextlib import contextmanager
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from mole import local_audio
from mole.assets import bank_asset
from mole.voice import VoiceError, voice_turn


def test_capture_closes_before_playback_and_recognition() -> None:
    operations: list[str] = []

    def record(_: Event) -> bytes:
        operations.extend(["open mic", "close mic"])
        return b"recorded"

    def transcribe(wav: bytes) -> str:
        assert wav == b"recorded"
        operations.append("transcribe")
        return "Mole en línea."

    text = voice_turn(
        record, transcribe, Event(), Event(), lambda: operations.append("play cue")
    )
    assert text == "Mole en línea."
    assert operations == ["open mic", "close mic", "play cue", "transcribe"]


def test_cancel_during_capture_discards_audio() -> None:
    cancel = Event()

    def record(_: Event) -> bytes:
        cancel.set()
        return b"discarded"

    speak, cue = Mock(), Mock()
    assert voice_turn(record, speak, Event(), cancel, cue) is None
    speak.assert_not_called()
    cue.assert_not_called()


def test_already_released_never_opens_the_microphone() -> None:
    release = Event()
    release.set()
    record = Mock()
    assert voice_turn(record, Mock(), release, Event()) is None
    record.assert_not_called()


def test_empty_capture_does_not_run_recognition() -> None:
    speak = Mock()
    assert voice_turn(Mock(return_value=b""), speak, Event(), Event()) == ""
    speak.assert_not_called()


def test_capture_bounds_memory_and_closes_stream(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operations = []

    @contextmanager
    def input_stream(**settings):
        operations.append("open")
        settings["callback"](
            b"\x00\x01" * 100, 100, None, SimpleNamespace(input_overflow=False)
        )
        try:
            yield
        finally:
            operations.append("close")

    sd = SimpleNamespace(PortAudioError=RuntimeError, RawInputStream=input_stream)
    monkeypatch.setattr(local_audio, "voice_module", lambda _: sd)
    monkeypatch.setattr(local_audio, "input_format", lambda _: (5, 1))
    result = local_audio.record_wav(None, Event())
    with wave.open(BytesIO(result), "rb") as wav:
        assert wav.getframerate() == 5
        assert wav.getnframes() == 75
    assert operations == ["open", "close"]


def test_follow_up_waits_for_speech_and_finishes_after_a_pause(monkeypatch):
    status = SimpleNamespace(input_overflow=False)

    @contextmanager
    def input_stream(**settings):
        receive = settings["callback"]
        receive(b"\0\0" * 100, 100, None, status)
        receive(b"\0\x10" * 20, 20, None, status)
        receive(b"\0\0" * 100, 100, None, status)
        receive(b"\0\x10" * 20, 20, None, status)  # Already finished.
        yield

    sd = SimpleNamespace(PortAudioError=RuntimeError, RawInputStream=input_stream)
    monkeypatch.setattr(local_audio, "voice_module", lambda _: sd)
    monkeypatch.setattr(local_audio, "input_format", lambda _: (100, 1))
    data = local_audio.record_wav(None, Event(), end_after_speech=True)
    with wave.open(BytesIO(data), "rb") as wav:
        assert wav.getnframes() == 220


def test_dead_device_closes_at_time_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    stream = Mock()
    stream.return_value.__enter__ = Mock()
    stream.return_value.__exit__ = Mock()
    sd = SimpleNamespace(PortAudioError=RuntimeError, RawInputStream=stream)
    monkeypatch.setattr(local_audio, "voice_module", lambda _: sd)
    monkeypatch.setattr(local_audio, "input_format", lambda _: (16_000, 1))
    monkeypatch.setattr(local_audio, "monotonic", Mock(side_effect=[0, 16]))
    assert not local_audio.record_wav(None, Event())
    stream.return_value.__exit__.assert_called_once()


def test_missing_tokenizer_fails_before_backend_can_load(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "model.bin").write_bytes(b"fixture")
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    backend = Mock()
    monkeypatch.setattr(local_audio, "voice_module", backend)
    with pytest.raises(VoiceError, match="Falta el modelo"):
        local_audio.recognizer(tmp_path)
    backend.assert_not_called()


@pytest.mark.parametrize("size", ["base", "small"])
def test_recognizer_enables_local_int8_spanish_and_vad(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, size: str
) -> None:
    tmp_path = tmp_path / size
    tmp_path.mkdir()
    for name in local_audio.MODEL_FILES:
        (tmp_path / name).write_bytes(b"fixture")
    whisper = Mock()
    model = whisper.WhisperModel.return_value
    model.transcribe.return_value = (iter([SimpleNamespace(text=" Hola. ")]), None)
    monkeypatch.setattr(local_audio, "voice_module", lambda _: whisper)
    samples = SimpleNamespace(size=16_000)
    decoder = Mock(return_value=samples)
    monkeypatch.setattr(local_audio, "decode_wav", decoder)
    assert local_audio.recognizer(tmp_path)(b"audio") == "Hola."
    whisper.WhisperModel.assert_called_once_with(
        str(tmp_path), device="cpu", compute_type="int8", local_files_only=True
    )
    args, kwargs = model.transcribe.call_args
    decoder.assert_called_once_with(b"audio")
    assert args[0] is samples
    assert kwargs["language"] == "es"
    assert kwargs["vad_filter"] is True
    if size == "small":
        assert kwargs["beam_size"] == 5
        assert kwargs["vad_parameters"]["speech_pad_ms"] == 650
        assert "OpenClaw" in kwargs["hotwords"]
    else:
        assert kwargs["beam_size"] == 3
        assert kwargs["hotwords"] is None


def test_voice_manifest_cannot_select_an_outside_file(tmp_path: Path) -> None:
    root = tmp_path / "voice"
    root.mkdir()
    (tmp_path / "outside.wav").touch()
    manifest = {"clips": {"startup.ready": {"path": "../outside.wav"}}}
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(VoiceError, match="WAV válido"):
        bank_asset(tmp_path, "voice", "startup.ready")


@pytest.mark.skipif(
    find_spec("faster_whisper") is None, reason="voice extra is optional"
)
@pytest.mark.parametrize("from_file", [False, True])
def test_optional_decoder_resamples_stereo_wav(tmp_path: Path, from_file: bool) -> None:
    wav = BytesIO()
    with wave.open(wav, "wb") as writer:
        writer.setparams((2, 2, 44_100, 0, "NONE", "not compressed"))
        writer.writeframes(b"\x00\x20\x00\x20" * 44_100)
    source: Path | bytes = wav.getvalue()
    if from_file:
        source = tmp_path / "stereo.wav"
        source.write_bytes(wav.getvalue())
    samples = local_audio.decode_wav(source)
    assert samples.shape == (16_000,)
    assert samples.dtype.name == "float32"
    assert samples[8000] == pytest.approx(0.25, abs=0.001)


@pytest.mark.skipif(
    find_spec("faster_whisper") is None, reason="voice extra is optional"
)
def test_optional_decoder_reports_invalid_wav() -> None:
    with pytest.raises(VoiceError, match="No se ha podido leer el WAV"):
        local_audio.decode_wav(b"not a WAV")
