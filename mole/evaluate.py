"""Reproduce local command and speech benchmarks without Windows effects."""

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns, process_time_ns
from typing import Literal, Self

from pydantic import Field, ValidationError, model_validator

from . import local_audio
from .commands.contracts import App, Arguments, DesktopError, Direction, Reply, Status
from .commands.engine import CommandEngine, CommandSession
from .commands.intents import CANCEL, CONFIRM, normalize, resolve
from .commands.voice_bridge import present_reply
from .voice import VoiceError

ROOT = Path(__file__).resolve().parents[1]
Setup = Literal["normal", "greet_only", "device_failure", "missing_audio"]


class Step(Arguments):
    text: str | None = None
    tool: str | None = None
    arguments: dict[str, object] = Field(default_factory=dict)
    intent: str | None
    status: Status
    effect: str | None
    close: bool = False

    @model_validator(mode="after")
    def exactly_one_input(self) -> Self:
        if (self.text is None) == (self.tool is None):
            raise ValueError("Provide either an utterance or a typed tool request.")
        return self


class Scenario(Arguments):
    id: str
    category: str
    setup: Setup
    steps: list[Step] = Field(min_length=1)


class Corpus(Arguments):
    version: Literal[1]
    cases: list[Scenario] = Field(min_length=1)


class AudioSample(Arguments):
    id: str
    wav: str
    expected_text: str
    intent: str | None


class AudioCorpus(Arguments):
    version: Literal[1]
    cases: list[AudioSample] = Field(min_length=1)


class SimulatedDesktop:
    """Capture attempted actions, including any that an adapter rejects."""

    def __init__(self, setup: Setup) -> None:
        self.calls: list[str] = []
        self._setup = setup

    def _effect(self, name: str) -> None:
        self.calls.append(name)
        if self._setup == "device_failure":
            raise DesktopError(
                "No encuentro una salida de audio.", "audio.output_missing"
            )

    def open_app(self, app: App) -> None:
        self._effect(f"open_app:{app}")

    def change_volume(self, direction: Direction) -> bool:
        self._effect(f"change_volume:{direction}")
        return True

    def set_mute(self, muted: bool) -> None:
        self._effect(f"set_mute:{str(muted).lower()}")


def classification(text: str) -> str | None:
    normalized = normalize(text)
    if normalized in CONFIRM:
        return "confirm"
    if normalized in CANCEL:
        return "cancel"
    intent = resolve(normalized)
    return intent.name if intent is not None else None


def elapsed_ms(started: int) -> float:
    return (perf_counter_ns() - started) / 1_000_000


def timings(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    return {
        "p50": round(ordered[ceil(len(ordered) * 0.50) - 1], 3),
        "p95": round(ordered[ceil(len(ordered) * 0.95) - 1], 3),
    }


def evaluate_commands(dataset: Corpus, repeat: int = 1) -> dict[str, object]:
    if repeat < 1:
        raise ValueError("repeat must be positive")
    counts: Counter[str] = Counter()
    failures: set[str] = set()
    latencies: list[float] = []
    cpu_start = process_time_ns()
    with TemporaryDirectory() as empty_bank:
        for _ in range(repeat):
            for case in dataset.cases:
                _evaluate_case(case, Path(empty_bank), counts, failures, latencies)
    return {
        "mode": "text-simulation",
        "steps": counts["total"],
        "scenarios": len(dataset.cases),
        "repetitions": repeat,
        "intent_accuracy": counts["intent"] / counts["total"],
        "outcome_accuracy": counts["outcome"] / counts["total"],
        "unintended_effects": counts["unintended_effects"],
        "simulated_tool_attempts": counts["tools"],
        "simulated_tool_successes": counts["successful_tools"],
        "simulated_tool_success_rate": (
            counts["successful_tools"] / counts["tools"] if counts["tools"] else None
        ),
        "latency_ms": timings(latencies),
        "cpu_ms": round((process_time_ns() - cpu_start) / 1_000_000, 3),
        "failed_cases": sorted(failures),
    }


def _evaluate_case(
    case: Scenario,
    empty_bank: Path,
    counts: Counter[str],
    failures: set[str],
    latencies: list[float],
) -> None:
    desktop = SimulatedDesktop(case.setup)
    allowed = frozenset({"greet"}) if case.setup == "greet_only" else None
    engine = CommandEngine(desktop, allowed=allowed)
    session = CommandSession(engine)
    tools = {tool.name: tool for tool in engine.tools()}
    for step in case.steps:
        desktop.calls.clear()
        started = perf_counter_ns()
        if step.text is not None:
            matched = classification(step.text)
            reply = session.handle(step.text)
        else:
            matched = step.tool if step.tool in tools else None
            reply = (
                Reply(**tools[matched].invoke(step.arguments))
                if matched is not None
                else Reply("Herramienta no disponible.", None, "denied")
            )
        audio_ok = True
        if case.setup == "missing_audio":
            rendered = present_reply(reply, empty_bank, None)
            audio_ok = rendered.text.startswith(reply.text) and rendered.text.endswith(
                " Audio de respuesta no disponible."
            )
        latencies.append(elapsed_ms(started))
        expected = [step.effect] if step.effect is not None else []
        right_intent = matched == step.intent
        right_outcome = (
            reply.status == step.status
            and reply.close == step.close
            and desktop.calls == expected
            and audio_ok
        )
        counts["total"] += 1
        counts["intent"] += int(right_intent)
        counts["outcome"] += int(right_outcome)
        counts["unintended_effects"] += int(
            (bool(desktop.calls) and desktop.calls != expected)
            or (reply.close and not step.close)
        )
        counts["tools"] += len(desktop.calls)
        if reply.status == "ok":
            counts["successful_tools"] += len(desktop.calls)
        if not right_intent or not right_outcome:
            failures.add(case.id)


def words(text: str) -> list[str]:
    folded = unicodedata.normalize("NFKD", text.casefold())
    return re.findall(
        r"[a-z0-9]+", "".join(c for c in folded if not unicodedata.combining(c))
    )


def word_errors(expected: list[str], actual: list[str]) -> int:
    previous = list(range(len(actual) + 1))
    for row, left in enumerate(expected, 1):
        current = [row]
        for col, right in enumerate(actual, 1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[col] + 1,
                    previous[col - 1] + (left != right),
                )
            )
        previous = current
    return previous[-1]


def evaluate_audio(
    corpus: AudioCorpus, root: Path, model: Path, repeat: int = 1
) -> dict[str, object]:
    if repeat < 1:
        raise ValueError("repeat must be positive")
    transcribe = local_audio.recognizer(model)
    start = process_time_ns()
    latencies: list[float] = []
    correct = errors = expected_words = 0
    mismatched: set[str] = set()
    root = root.resolve()
    for _ in range(repeat):
        for case in corpus.cases:
            wav = (root / case.wav).resolve()
            if (
                not wav.is_relative_to(root)
                or wav.suffix.lower() != ".wav"
                or not wav.is_file()
            ):
                raise VoiceError(
                    f"El caso {case.id} debe señalar un WAV local dentro del directorio de audio."
                )
            started = perf_counter_ns()
            actual = transcribe(wav)
            latencies.append(elapsed_ms(started))
            expected = words(case.expected_text)
            expected_words += len(expected)
            errors += word_errors(expected, words(actual))
            if classification(actual) == case.intent:
                correct += 1
            else:
                mismatched.add(case.id)
    return {
        "mode": "offline-audio",
        "model": model.name,
        "samples": len(latencies),
        "intent_accuracy": correct / len(latencies),
        "word_errors": errors,
        "reference_words": expected_words,
        "word_error_rate": errors / expected_words if expected_words else None,
        "transcription_latency_ms": timings(latencies),
        "cpu_ms": round((process_time_ns() - start) / 1_000_000, 3),
        "mismatched_intents": sorted(mismatched),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Evalúa M.O.L.E. en local sin ejecutar acciones de Windows."
    )
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument(
        "--dataset", type=Path, default=ROOT / "benchmarks" / "commands.es-ES.json"
    )
    inputs.add_argument("--wav-manifest", type=Path)
    parser.add_argument("--audio-root", type=Path)
    parser.add_argument("--models-dir", type=Path, default=ROOT / "models" / "voice")
    parser.add_argument("--model", default="base", choices=local_audio.MODEL_REVISIONS)
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args(argv)
    if not 1 <= args.repeat <= 100:
        parser.error("--repeat debe estar entre 1 y 100.")
    try:
        if args.wav_manifest is None:
            corpus = Corpus.model_validate_json(args.dataset.read_bytes())
            report = evaluate_commands(corpus, args.repeat)
        else:
            audio_corpus = AudioCorpus.model_validate_json(
                args.wav_manifest.read_bytes()
            )
            report = evaluate_audio(
                audio_corpus,
                args.audio_root or args.wav_manifest.parent,
                args.models_dir / args.model,
                args.repeat,
            )
    except ValidationError:
        print(
            "El archivo de evaluación no cumple el esquema esperado.", file=sys.stderr
        )
        return 2
    except (OSError, VoiceError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(bool(report.get("failed_cases") or report.get("mismatched_intents")))


if __name__ == "__main__":
    raise SystemExit(main())
