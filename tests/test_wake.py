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
from mole.voice import SpokenReply, VoiceError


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

    def show(
        record,
        transcribe,
        cue,
        *,
        respond,
        respond_confirmation,
        record_answer,
        transcribe_approval,
        recorder,
        wake,
        timers,
        timer_notice,
    ):
        assert wake.listen(Event(), Event())
        assert callable(respond_confirmation)
        assert callable(record_answer)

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


@pytest.mark.parametrize("wake_download_fails", [False, True])
def test_talk_can_prepare_missing_models_and_keep_manual_capture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, wake_download_fails: bool
) -> None:
    from mole import local_audio

    ptt = pytest.importorskip("mole.ptt")
    prepare_voice = Mock()
    prepare_wake = Mock(
        side_effect=VoiceError("descarga fallida") if wake_download_fails else None
    )
    show = Mock()
    monkeypatch.setattr(local_audio, "input_format", lambda _: (16000, 1))
    monkeypatch.setattr(local_audio, "model_ready", lambda _: False)
    monkeypatch.setattr(local_audio, "provision_model", prepare_voice)
    monkeypatch.setattr(local_audio, "recognizer", lambda _: Mock())
    monkeypatch.setattr(wake, "model_ready", lambda _: False)
    monkeypatch.setattr(wake, "fetch_model", prepare_wake)
    monkeypatch.setattr(ptt, "show_ptt", show)

    assert (
        main(
            [
                "--models-dir",
                str(tmp_path),
                "--wake-models-dir",
                str(tmp_path),
                "talk",
                "--wake",
                "--prepare-models",
            ]
        )
        == 0
    )
    prepare_voice.assert_called_once_with("small", tmp_path)
    prepare_wake.assert_called_once_with(tmp_path)
    assert callable(show.call_args.args[0])
    assert (show.call_args.kwargs["wake"] is None) is wake_download_fails


def test_normal_talk_uses_an_installed_base_when_small_cannot_be_prepared(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from mole import local_audio

    ptt = pytest.importorskip("mole.ptt")
    monkeypatch.setattr(local_audio, "input_format", lambda _: (16000, 1))
    monkeypatch.setattr(local_audio, "model_ready", lambda path: path.name == "base")
    monkeypatch.setattr(
        local_audio, "provision_model", Mock(side_effect=VoiceError("sin conexión"))
    )
    recognizer = Mock()
    monkeypatch.setattr(local_audio, "recognizer", recognizer)
    monkeypatch.setattr(ptt, "show_ptt", Mock())
    assert main(["--models-dir", str(tmp_path), "talk", "--prepare-models"]) == 0
    recognizer.assert_called_once_with(tmp_path / "base")


def test_window_arms_at_start_and_keeps_wake_available_without_focus(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ptt = pytest.importorskip("mole.ptt")
    root = Mock()
    root.focus_displayof.return_value = None
    timers: list[Callable[[], None]] = []
    idle: list[Callable[[], None]] = []
    workers: list[Callable[[], None]] = []
    bindings: dict[str, Callable[[object], None]] = {}
    protocols: dict[str, Callable[[], None]] = {}
    view = Mock()
    calls: list[str] = []

    def submit_thread(
        *, target: Callable[..., None], args: tuple[object, ...], name: str
    ) -> Mock:
        return Mock(start=lambda: workers.append(lambda: target(*args)))

    def listen(stop: Event, opened: Event) -> bool:
        if stop.is_set():
            calls.append("paused")
            return False
        calls.append("wake closed")
        return True

    def capture(_: Event, __: Event) -> bytes:
        calls.append("command captured")
        return b"wav"

    def play_reply(transcript, report=None) -> SpokenReply:
        assert not workers
        calls.append("reply ready")

        def narrate(stop: Event, ready: Callable[[], None]) -> None:
            ready()
            assert view.audio_state.call_args.args[1] == "Detener audio"
            assert not stop.is_set()
            calls.append("reply played")

        return SpokenReply("Hola", stream=narrate)

    def exercise_window() -> None:
        idle.pop(0)()  # The window arms without clicking any control.
        assert len(workers) == 1
        bindings["<FocusOut>"](object())
        idle.pop(0)()
        workers.pop(0)()
        timers.pop(0)()
        workers.pop(0)()
        timers.pop(0)()
        assert calls == ["wake closed", "command captured", "reply ready"]
        assert not workers  # Do not rearm the microphone while audio is pending.
        idle.pop(0)()
        assert len(workers) == 1
        view.reply.assert_called_once_with("Hola")
        assert view.audio_state.call_args.args[1] == "Detener audio"
        view.audio_state.call_args.args[2]()
        workers.pop(0)()
        timers.pop(0)()
        assert calls[-1] == "reply ready"
        assert len(workers) == 1

        view.audio_state.call_args.args[2]()  # Replay without another capture.
        workers.pop(0)()
        timers.pop(0)()
        assert calls[-1] == "paused"
        workers.pop(0)()
        timers.pop(0)()
        assert calls[-1] == "reply played"
        assert len(workers) == 1

        view.wake_button.configure.call_args.kwargs["command"]()
        workers.pop(0)()
        timers.pop(0)()
        assert calls[-1] == "paused"
        assert not workers

        view.wake_button.configure.call_args.kwargs["command"]()
        assert len(workers) == 1
        protocols["WM_DELETE_WINDOW"]()
        workers.pop(0)()
        timers.pop(0)()
        assert calls[-1] == "paused"
        root.destroy.assert_called_once_with()

    monkeypatch.setattr(ptt.tk, "Tk", lambda: root)
    monkeypatch.setattr(ptt, "ChatWindow", Mock(return_value=view))
    monkeypatch.setattr(ptt, "Thread", submit_thread)
    root.bind.side_effect = bindings.__setitem__
    root.protocol.side_effect = protocols.__setitem__
    root.after_idle.side_effect = idle.append
    root.after.side_effect = lambda _delay, fn, *args: timers.append(lambda: fn(*args))
    root.mainloop.side_effect = exercise_window

    ptt.show_ptt(
        capture,
        lambda _: "Hola, Mole",
        respond=play_reply,
        wake=ptt.WakeMode(listen, capture),
    )


@pytest.mark.parametrize("pause_during_playback", [False, True])
@pytest.mark.parametrize("approval_required", [False, True])
def test_confirmation_reopens_capture_only_after_narration(
    monkeypatch: pytest.MonkeyPatch,
    pause_during_playback: bool,
    approval_required: bool,
) -> None:
    ptt = pytest.importorskip("mole.ptt")
    root = Mock()
    view = Mock()
    timers: list[Callable[[], None]] = []
    idle: list[Callable[[], None]] = []
    workers: list[tuple[str, Callable[[], None]]] = []
    events: list[str] = []

    def submit_thread(
        *, target: Callable[..., None], args: tuple[object, ...], name: str
    ) -> Mock:
        return Mock(start=lambda: workers.append((name, lambda: target(*args))))

    def run_worker(name: str) -> None:
        queued, run = workers.pop(0)
        assert queued == name
        run()
        timers.pop(0)()

    def capture(_: Event, __: Event) -> bytes:
        events.append("capture")
        return b"wav"

    def narrate(_: Event, ready: Callable[[], None]) -> None:
        ready()
        events.append("narration")
        assert not workers

    respond = Mock(
        return_value=SpokenReply(
            "¿Lo borro?",
            stream=narrate,
            confirmation=True,
            approval_required=approval_required,
        )
    )
    confirm = Mock(return_value=SpokenReply("Cancelado."))
    transcripts = iter(("Cancela mi evento", "cancela"))
    approval = Mock(return_value="cancela")

    def exercise() -> None:
        idle.pop(0)()
        run_worker("mole-wake")
        run_worker("mole-voice")
        idle.pop(0)()
        assert events == ["capture"]
        if pause_during_playback:
            view.wake_button.configure.call_args.kwargs["command"]()
        run_worker("mole-playback")
        assert events == ["capture", "narration"]
        if pause_during_playback:
            assert not workers
            confirm.assert_not_called()
            approval.assert_not_called()
        else:
            run_worker("mole-voice")
            assert events == ["capture", "narration", "capture"]
            confirm.assert_called_once()
            assert confirm.call_args.args[0] == "cancela"
            assert approval.call_count == int(approval_required)
            assert workers[0][0] == "mole-wake"

    monkeypatch.setattr(ptt.tk, "Tk", lambda: root)
    monkeypatch.setattr(ptt, "ChatWindow", Mock(return_value=view))
    monkeypatch.setattr(ptt, "Thread", submit_thread)
    root.after_idle.side_effect = idle.append
    root.after.side_effect = lambda _delay, fn, *args: timers.append(lambda: fn(*args))
    root.mainloop.side_effect = exercise
    ptt.show_ptt(
        capture,
        lambda _: next(transcripts),
        respond=respond,
        respond_confirmation=confirm,
        transcribe_approval=approval,
        wake=ptt.WakeMode(lambda _stop, _opened: True, capture),
    )
