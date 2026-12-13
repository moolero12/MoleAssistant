import json
import wave
from collections.abc import Callable
from contextlib import contextmanager
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from mole import wake, wake_eval
from mole.__main__ import main
from mole.commands.contracts import NotesSummary
from mole.commands.notes import FastApiNotes
from mole.voice import VoiceError


def recognized(
    text: str = "oye mole", confidence: float = 0.9, second_start: float = 0.6
) -> str:
    return json.dumps(
        {
            "text": text,
            "result": [
                {"word": "oye", "conf": confidence, "end": 0.5},
                {"word": "mole", "conf": confidence, "start": second_start},
            ],
        }
    )


@pytest.mark.parametrize(
    ("text", "confidence", "start", "accepted"),
    [
        ("oye mole", 0.9, 0.6, True),
        ("hola mole", 1.0, 0.6, False),
        ("oye mole abre la calculadora", 1.0, 0.6, False),
        ("oye mole", 0.4, 0.6, False),
        ("oye mole", 1.0, 1.4, False),
    ],
)
def test_accepts_the_exact_confident_pair(
    text: str, confidence: float, start: float, accepted: bool
) -> None:
    assert wake.matches_wake(recognized(text, confidence, start)) is accepted


def test_detector_ignores_partial_results() -> None:
    recognizer = Mock()
    recognizer.AcceptWaveform.side_effect = [False, True]
    recognizer.Result.return_value = recognized()
    detector = wake.Detector(recognizer)
    assert not detector.feed(b"unfinished")
    recognizer.Result.assert_not_called()
    assert detector.feed(b"complete")
    recognizer.Result.assert_called_once_with()


def test_listener_closes_mic_before_reporting_activation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operations: list[str] = []

    @contextmanager
    def stream(**settings):
        operations.append("open")
        settings["callback"](b"pcm", 1600, None, SimpleNamespace(input_overflow=False))
        try:
            yield SimpleNamespace(active=True)
        finally:
            operations.append("close")

    detector = Mock()
    detector.feed.return_value = True
    monkeypatch.setattr(wake, "detector_factory", lambda _: lambda rate: detector)
    monkeypatch.setattr(wake, "input_format", lambda _: (16000, 1))
    monkeypatch.setattr(
        wake,
        "voice_module",
        lambda _: SimpleNamespace(PortAudioError=RuntimeError, RawInputStream=stream),
    )
    opened = Event()
    assert wake.wake_listener(tmp_path, None)(Event(), opened)
    assert opened.is_set()
    detector.feed.assert_called_once_with(b"pcm")
    assert operations == ["open", "close"]


def test_cancel_before_arming_never_opens_audio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stop = Event()
    stop.set()
    query = Mock()
    monkeypatch.setattr(wake, "input_format", query)
    assert not wake.wake_listener(tmp_path, None)(stop, Event())
    query.assert_not_called()


def test_missing_model_never_imports_the_detector(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    loader = Mock()
    monkeypatch.setattr(wake, "import_module", loader)
    with pytest.raises(VoiceError, match="Falta el modelo"):
        wake.detector_factory(tmp_path)(16000)
    loader.assert_not_called()


def test_archive_with_wrong_digest_is_not_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = Mock()
    fake.__enter__ = Mock(return_value=Mock(read=Mock(return_value=b"unexpected")))
    fake.__exit__ = Mock()
    monkeypatch.setattr(wake, "urlopen", Mock(return_value=fake))
    with pytest.raises(VoiceError, match="SHA-256"):
        wake.fetch_model(tmp_path)
    assert not (tmp_path / wake.MODEL_NAME).exists()


def test_wav_evaluation_reports_misses_and_false_activations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = {
        "version": 1,
        "cases": [
            {"id": "wake", "wav": "wake.wav", "wake": True},
            {"id": "negative", "wav": "negative.wav", "wake": False},
        ],
    }
    for name in ("wake.wav", "negative.wav"):
        with wave.open(str(tmp_path / name), "wb") as file:
            file.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            file.writeframes(bytes(3200))
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    missed = Mock(feed=Mock(return_value=False))
    false_positive = Mock(feed=Mock(side_effect=[True] + [False] * 15))
    monkeypatch.setattr(
        wake_eval,
        "detector_factory",
        lambda _: Mock(side_effect=[missed, false_positive]),
    )
    report = wake_eval.evaluate_manifest(manifest, tmp_path)
    assert report["misses"] == 1
    assert report["false_activations"] == 1
    assert report["negative_audio_seconds"] == 0.1
    assert report["mismatched_cases"] == ["wake", "negative"]


@pytest.mark.skipif(find_spec("vosk") is None, reason="wake extra is optional")
def test_optional_vosk_native_library_loads_without_model_or_device() -> None:
    sdk = import_module("vosk")
    assert callable(sdk.KaldiRecognizer)
    assert callable(sdk.Model)


def test_talk_routes_manual_and_wake_capture_to_the_same_notes_capability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mole import local_audio
    from mole.voice import voice_turn

    ptt = pytest.importorskip("mole.ptt")
    notes = Mock()
    notes.summarize.side_effect = [
        NotesSummary(
            ruta="openclaw", resumen="Respuesta principal", fuentes=["decisiones.md"]
        ),
        NotesSummary(
            ruta="groq_directo",
            resumen="Respuesta de respaldo",
            fuentes=["pendientes.md"],
        ),
    ]
    monkeypatch.setattr(FastApiNotes, "from_environment", lambda: notes)
    monkeypatch.setattr(local_audio, "input_format", lambda _: (16000, 1))
    monkeypatch.setattr(
        local_audio,
        "recognizer",
        lambda _: lambda _wav: "Resume las notas del proyecto",
    )
    capture = Mock(return_value=b"wav")
    monkeypatch.setattr(local_audio, "record_wav", capture)
    listener = Mock(return_value=True)
    monkeypatch.setattr(wake, "wake_listener", lambda *_: listener)

    def show(record, transcribe, cue, *, respond, recorder, wake):
        assert wake.listen(Event(), Event())

        def capture_turn(source: Callable[[Event, Event], bytes]) -> str | None:
            return voice_turn(
                lambda release: source(release, Event()), transcribe, Event(), Event()
            )

        replies = []
        for source in (record, wake.record):
            transcript = capture_turn(source)
            assert transcript
            replies.append(respond(transcript).text)
        assert "OpenClaw" in replies[0] and "decisiones.md" in replies[0]
        assert "Groq directo" in replies[1] and "pendientes.md" in replies[1]

    monkeypatch.setattr(ptt, "show_ptt", show)
    assert main(["talk", "--commands", "--remote-notes", "--wake"]) == 0
    assert notes.summarize.call_count == 2
    assert capture.call_args_list[0].kwargs == {}
    assert capture.call_args_list[1].kwargs == {"seconds": wake.WAKE_CAPTURE_SECONDS}
