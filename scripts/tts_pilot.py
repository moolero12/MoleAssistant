"""Benchmark an isolated Kokoro installation with synthetic MOLE replies."""

import argparse
import json
import wave
from importlib import import_module
from pathlib import Path
from statistics import median
from time import perf_counter

MODELS = {"fp32": "kokoro-v1.0.onnx", "int8": "kokoro-v1.0.int8.onnx"}
VOICES = ("ef_dora", "em_alex", "em_santa")
PHRASES = (
    "Buenas. ¿En qué te echo una mano?",
    "Listo, ya tienes la calculadora.",
    "Esta semana tienes tres eventos. El primero es el miércoles a las diez y media, una tutoría.",
    "He resumido las notas. Primero, probar la voz del asistente. Después, revisar el calendario.",
    "No he podido consultarlo. Prueba de nuevo en un momento.",
)
RATE = 24_000


def benchmark(models: Path, output: Path, precision: str) -> dict[str, object]:
    # Keep these heavy dependencies in the Linux pilot environment.
    numpy = import_module("numpy")
    resource = import_module("resource")
    sdk = import_module("kokoro_onnx")
    output.mkdir(parents=True, exist_ok=True)
    started = perf_counter()
    model = sdk.Kokoro(str(models / MODELS[precision]), str(models / "voices-v1.0.bin"))
    model_load = perf_counter() - started

    timings: list[dict[str, object]] = []
    elapsed_values: list[float] = []
    silence = bytes(RATE)
    for voice in VOICES:
        path = output / f"kokoro-{precision}-{voice}.wav"
        with wave.open(str(path), "wb") as clip:
            clip.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            for index, phrase in enumerate(PHRASES, start=1):
                started = perf_counter()
                samples, rate = model.create(phrase, voice=voice, lang="es")
                elapsed = perf_counter() - started
                if (
                    rate != RATE
                    or samples.size == 0
                    or not numpy.isfinite(samples).all()
                ):
                    raise ValueError(
                        f"Invalid speech samples for {voice}, phrase {index}"
                    )
                if float(numpy.max(numpy.abs(samples))) < 0.001:
                    raise ValueError(
                        f"Silent speech samples for {voice}, phrase {index}"
                    )
                audio_seconds = samples.size / rate
                pcm = (numpy.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
                clip.writeframes(pcm.tobytes())
                if index < len(PHRASES):
                    clip.writeframes(silence)
                elapsed_values.append(elapsed)
                timings.append(
                    {
                        "voice": voice,
                        "phrase": index,
                        "generation_seconds": round(elapsed, 3),
                        "audio_seconds": round(audio_seconds, 3),
                    }
                )

    return {
        "model": MODELS[precision],
        "model_load_seconds": round(model_load, 3),
        "first_generation_seconds": round(elapsed_values[0], 3),
        "warm_median_seconds": round(median(elapsed_values[1:]), 3),
        "slowest_seconds": round(max(elapsed_values), 3),
        "peak_rss_mib": round(
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1
        ),
        "phrases": PHRASES,
        "samples": timings,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--precision", choices=MODELS, required=True)
    parser.add_argument("--models", type=Path, default=Path("models"))
    parser.add_argument("--output", type=Path, default=Path("output"))
    args = parser.parse_args()
    report = benchmark(args.models, args.output, args.precision)
    destination = args.output / f"kokoro-{args.precision}.json"
    destination.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                key: value
                for key, value in report.items()
                if key not in {"samples", "phrases"}
            }
        )
    )


if __name__ == "__main__":
    main()
