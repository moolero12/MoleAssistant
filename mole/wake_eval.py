"""Replay labelled WAVs through the same streaming detector as the mic."""

import wave
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError

from .commands.contracts import Arguments
from .voice import VoiceError
from .wake import Detector, detector_factory

TAIL_BLOCKS = 15


class Sample(Arguments):
    id: str
    wav: str
    wake: bool


class Corpus(Arguments):
    version: Literal[1]
    cases: list[Sample] = Field(min_length=1)


def _play_wav(path: Path, create: Callable[[int], Detector]) -> tuple[float, int]:
    try:
        with wave.open(str(path), "rb") as wav:
            rate = wav.getframerate()
            if (
                wav.getnchannels() != 1
                or wav.getsampwidth() != 2
                or not 16_000 <= rate <= 96_000
                or not wav.getnframes()
            ):
                raise VoiceError(
                    "Cada muestra debe ser WAV PCM mono de 16 bits, entre 16 y 96 kHz."
                )
            detector = create(rate)
            expected = wav.getnframes() * 2
            received = hits = 0
            while pcm := wav.readframes(rate // 10):
                received += len(pcm)
                hits += int(detector.feed(pcm))
            if received != expected:
                raise VoiceError("El WAV de evaluación está incompleto.")
            # Give the live endpoint detector the same trailing pause as a speaker.
            silence = bytes((rate // 10) * 2)
            for _ in range(TAIL_BLOCKS):
                hits += int(detector.feed(silence))
            return wav.getnframes() / rate, hits
    except (OSError, EOFError, wave.Error) as error:
        raise VoiceError("No se pudo leer un WAV de evaluación.") from error


def evaluate_manifest(manifest: Path, model_root: Path) -> dict[str, object]:
    try:
        corpus = Corpus.model_validate_json(manifest.read_bytes())
    except (OSError, ValidationError) as error:
        raise VoiceError(
            "El manifiesto de activación no se puede leer o no cumple el esquema."
        ) from error
    if not any(case.wake for case in corpus.cases) or all(
        case.wake for case in corpus.cases
    ):
        raise VoiceError("Incluye casos con la frase de activación y casos sin ella.")
    if len({case.id for case in corpus.cases}) != len(corpus.cases):
        raise VoiceError("Los IDs de los casos de activación deben ser únicos.")
    root = manifest.parent.resolve()
    create = detector_factory(model_root)
    positive = detected = negative = false_activations = 0
    negative_seconds = 0.0
    mismatches = []
    for case in corpus.cases:
        path = (root / case.wav).resolve()
        if not path.is_relative_to(root) or path.suffix.lower() != ".wav":
            raise VoiceError(
                "Los casos deben señalar WAV dentro del directorio del manifiesto."
            )
        duration, activations = _play_wav(path, create)
        if case.wake:
            positive += 1
            detected += int(activations > 0)
        else:
            negative += 1
            negative_seconds += duration
            false_activations += activations
        if bool(activations) != case.wake:
            mismatches.append(case.id)
    return {
        "positive_samples": positive,
        "positive_detections": detected,
        "misses": positive - detected,
        "negative_samples": negative,
        "false_activations": false_activations,
        "negative_audio_seconds": round(negative_seconds, 3),
        "silence_padding_per_sample_seconds": TAIL_BLOCKS / 10,
        "mismatched_cases": mismatches,
    }
