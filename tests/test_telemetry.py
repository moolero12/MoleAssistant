import json
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from mole import telemetry
from mole.telemetry import (
    Jsonl,
    LangfuseSink,
    Outcome,
    Phase,
    Recorder,
    TraceRecord,
    phase,
)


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
