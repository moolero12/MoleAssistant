import json
from contextlib import nullcontext
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from mole import telemetry
from mole.commands.engine import CommandEngine, CommandSession
from mole.telemetry import (
    Jsonl,
    LangfuseSink,
    Outcome,
    Phase,
    Recorder,
    TraceRecord,
    phase,
)
from mole.voice import voice_turn


def test_local_log_uses_stable_session_unique_runs_and_allowlisted_metadata(
    tmp_path: Path,
) -> None:
    file = tmp_path / "metrics.jsonl"
    recorder = Recorder(Jsonl(file), model="base")
    for action in ("open_app", "secret path from an unsafe adapter"):
        with recorder.turn(), phase(Phase.EXECUTION, capability=action) as mark:
            mark.outcome = Outcome.DENIED
            telemetry.finish_as(Outcome.DENIED)
    text = file.read_text(encoding="utf-8")
    first, second = map(json.loads, text.splitlines())
    assert first["session_id"] == second["session_id"]
    assert first["run_id"] != second["run_id"]
    assert first["model"] == "base"
    assert first["phases"][0]["capability"] == "open_app"
    assert second["phases"][0]["capability"] is None
    assert first["phases"][0]["elapsed_ms"] >= 0
    assert first["status"] == "denied"
    assert "secret" not in text


def test_errors_are_measured_without_exception_details() -> None:
    records: list[TraceRecord] = []
    with (
        pytest.raises(RuntimeError, match="sensitive"),
        Recorder(records.append).turn(),
        phase(Phase.PLAYBACK),
    ):
        raise RuntimeError("sensitive exception payload")
    assert records[0]["status"] == "error"
    assert records[0]["phases"][0]["status"] == "error"
    assert "sensitive" not in json.dumps(records)


def test_failing_sink_does_not_prevent_local_metrics(tmp_path: Path) -> None:
    unhealthy = Mock(side_effect=RuntimeError("remote is offline"))
    file = tmp_path / "metrics.jsonl"
    recorder = Recorder(unhealthy, Jsonl(file))
    for _ in range(2):
        with recorder.turn(), phase(Phase.TRANSCRIPTION):
            pass
    unhealthy.assert_called_once()
    assert len(file.read_text(encoding="utf-8").splitlines()) == 2


def test_opt_in_required_even_with_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    remote = Mock()
    monkeypatch.setattr(telemetry, "langfuse_sink", remote)
    file = tmp_path / "metrics.jsonl"
    assert telemetry.configure(None, False, kind="voice") == (None, None)
    recorder, flush = telemetry.configure(file, False, kind="console")
    assert recorder is not None
    with recorder.turn():
        pass
    assert flush is None
    remote.assert_not_called()
    assert json.loads(file.read_text(encoding="utf-8"))["kind"] == "console"


def test_missing_remote_credentials_fall_back_locally(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    loader = Mock()
    monkeypatch.setattr(telemetry, "import_module", loader)
    file = tmp_path / "metrics.jsonl"
    recorder, flush = telemetry.configure(file, True, kind="voice")
    assert recorder is not None
    assert flush is None
    with recorder.turn():
        pass
    loader.assert_not_called()
    assert file.is_file()


@pytest.mark.parametrize(
    ("variable", "endpoint"),
    [
        ("LANGFUSE_BASE_URL", "http://example.test"),
        ("LANGFUSE_HOST", "http://example.test"),
        ("LANGFUSE_BASE_URL", "https://"),
        ("LANGFUSE_BASE_URL", "https://example.test:invalid"),
        ("LANGFUSE_BASE_URL", "https://user@example.test"),
    ],
)
def test_unsafe_remote_endpoints_never_initialize_sdk(
    variable: str, endpoint: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("LANGFUSE_BASE_URL", raising=False)
    monkeypatch.delenv("LANGFUSE_HOST", raising=False)
    monkeypatch.setenv(variable, endpoint)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-test")
    loader = Mock()
    monkeypatch.setattr(telemetry, "import_module", loader)
    file = tmp_path / "metrics.jsonl"
    recorder, flush = telemetry.configure(file, True, kind="console")
    assert recorder is not None
    assert flush is None
    with recorder.turn():
        pass
    loader.assert_not_called()
    assert file.is_file()


def test_export_sends_the_same_projection_without_inputs_or_outputs() -> None:
    sdk = SimpleNamespace(propagate_attributes=Mock(return_value=nullcontext()))
    client = Mock()
    recorder = Recorder(
        LangfuseSink(sdk, client), kind="console", model="C:/private/custom-model"
    )
    with recorder.turn(), phase(Phase.INTENT) as mark:
        mark.outcome = Outcome.UNKNOWN
    payload = client.start_observation.call_args.kwargs
    assert payload["name"] == "mole.turn"
    assert payload["trace_context"] == {"trace_id": payload["metadata"]["run_id"]}
    assert payload["metadata"]["model"] is None
    assert payload["metadata"]["phases"][0]["status"] == "unknown"
    assert {"input", "output", "status_message"}.isdisjoint(payload)
    client.start_observation.return_value.end.assert_called_once_with()


def test_voice_and_graph_phases_share_a_turn_without_recording_raw_inputs() -> None:
    records: list[TraceRecord] = []
    session = CommandSession(CommandEngine(Mock()))
    with Recorder(records.append, model="base").turn():
        transcript = voice_turn(
            lambda _: b"private-audio",
            lambda _: "Abre correo privado",
            Event(),
            Event(),
        )
        assert transcript is not None
        assert session.handle(transcript).status == "denied"
    trace = records[0]
    assert trace["status"] == "denied"
    assert [item["phase"] for item in trace["phases"]] == [
        "capture",
        "transcription",
        "intent",
        "validation",
        "response",
    ]
    assert trace["phases"][2]["capability"] == "open_app"
    assert "private" not in json.dumps(trace)
    assert "correo" not in json.dumps(trace)


@pytest.mark.skipif(find_spec("langfuse") is None, reason="telemetry extra is optional")
def test_optional_sdk_uses_a_sanitized_in_memory_span(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-test")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "https://example.test")
    monkeypatch.setenv("LANGFUSE_RELEASE", "private-release")
    monkeypatch.setenv("LANGFUSE_TRACING_ENVIRONMENT", "private-environment")
    sdk = import_module("langfuse")
    exporter = import_module(
        "opentelemetry.sdk.trace.export.in_memory_span_exporter"
    ).InMemorySpanExporter()
    # Inject an exporter that can never dial a remote service.
    constructor = sdk.Langfuse
    factory = Mock(
        side_effect=lambda **kwargs: constructor(**kwargs, span_exporter=exporter)
    )
    monkeypatch.setattr(sdk, "Langfuse", factory)
    sink = telemetry.langfuse_sink()
    assert sink is not None
    assert factory.call_args.kwargs["base_url"] == "https://example.test"
    try:
        with (
            sdk.propagate_attributes(user_id="should-not-export"),
            Recorder(sink, model="base").turn(),
            phase(Phase.TRANSCRIPTION),
        ):
            pass
        sink.flush()
        (span,) = exporter.get_finished_spans()
        assert span.name == "mole.turn"
        attributes = dict(span.attributes)
        assert any("transcription" in str(value) for value in attributes.values())
        assert not any(key.endswith((".input", ".output")) for key in attributes)
        assert "should-not-export" not in json.dumps(attributes)
        assert attributes["langfuse.environment"] == "desktop"
        assert attributes["langfuse.release"] == "mole-local"
    finally:
        sink._client.shutdown()
