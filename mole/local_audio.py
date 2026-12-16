"""SoundDevice capture and playback, plus local Faster Whisper recognition."""

import wave
from array import array
from collections.abc import Callable, Iterator
from importlib import import_module
from io import BytesIO
from itertools import chain
from pathlib import Path
from threading import Event
from time import monotonic
from typing import Any

from .voice import MAX_RECORDING_SECONDS, VoiceError

PCM_FORMAT = "int16"
PCM_BYTES = 2
CUE_RATE = 24_000
WHISPER_RATE = 16_000
MODEL_REVISIONS = {
    "base": "ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66",
    "small": "536b0662742c02347bc0e980a01041f333bce120",
}
MODEL_FILES = ("model.bin", "config.json", "tokenizer.json")


def voice_module(name: str) -> Any:
    # Delay native imports so CLI help and unit tests need no audio extra.
    try:
        return import_module(name)
    except (ImportError, OSError) as error:
        raise VoiceError(
            f"No se puede cargar {name}. Comprueba `uv sync --locked --extra voice` y sus dependencias nativas."
        ) from error


def device_list() -> str:
    sd = voice_module("sounddevice")
    try:
        return str(sd.query_devices())
    except sd.PortAudioError as error:
        raise VoiceError(
            f"No se pueden consultar los dispositivos de audio. {error}"
        ) from error


def input_format(device: int | None) -> tuple[int, int]:
    sd = voice_module("sounddevice")
    try:
        info = sd.query_devices(device, "input")
        rate = round(info["default_samplerate"])
        try:
            sd.check_input_settings(
                device, channels=1, dtype=PCM_FORMAT, samplerate=rate
            )
        except sd.PortAudioError:
            if info["max_input_channels"] < 2:
                raise
            sd.check_input_settings(
                device, channels=2, dtype=PCM_FORMAT, samplerate=rate
            )
            return rate, 2
        return rate, 1
    except (ValueError, sd.PortAudioError) as error:
        raise VoiceError(f"Entrada de audio no disponible. {error}") from error


def check_output(device: int | None) -> None:
    sd = voice_module("sounddevice")
    try:
        sd.check_output_settings(
            device, channels=1, dtype=PCM_FORMAT, samplerate=CUE_RATE
        )
    except (ValueError, sd.PortAudioError) as error:
        raise VoiceError(f"Salida WAV mono a 24 kHz no disponible. {error}") from error


def record_wav(
    device: int | None,
    release: Event,
    opened: Event | None = None,
    *,
    seconds: int = MAX_RECORDING_SECONDS,
    end_after_speech: bool = False,
) -> bytes:
    if not 1 <= seconds <= MAX_RECORDING_SECONDS:
        raise VoiceError("La captura debe durar entre 1 y 15 segundos.")
    sd = voice_module("sounddevice")
    rate, channels = input_format(device)
    max_bytes = rate * channels * PCM_BYTES * seconds
    pcm = bytearray()
    if release.is_set():
        return b""
    full = Event()
    overflowed = False
    heard_voice = False
    quiet_frames = 0

    def receive(indata: Any, frames: int, _timing: Any, status: Any) -> None:
        nonlocal overflowed, heard_voice, quiet_frames
        if status.input_overflow:
            overflowed = True
            full.set()
        if not release.is_set() and not full.is_set():
            chunk = bytes(indata)[: max_bytes - len(pcm)]
            pcm.extend(chunk)
            if end_after_speech:
                # End after a quiet pause, but keep the hard time limit for silence/noise.
                samples = array("h", chunk)[::8]
                louder = bool(samples) and sum(
                    value * value for value in samples
                ) > 400**2 * len(samples)
                heard_voice |= louder
                quiet_frames = 0 if louder else quiet_frames + frames
                if heard_voice and quiet_frames >= rate:
                    full.set()
            if len(pcm) == max_bytes:
                full.set()

    try:
        # A wall-clock limit also closes the mic if a device stops sending frames.
        with sd.RawInputStream(
            device=device,
            samplerate=rate,
            channels=channels,
            dtype=PCM_FORMAT,
            callback=receive,
        ):
            if opened is not None:
                opened.set()
            deadline = monotonic() + seconds
            while (
                not full.is_set() and monotonic() < deadline and not release.wait(0.02)
            ):
                pass
    except (ValueError, sd.PortAudioError) as error:
        raise VoiceError(f"No se ha podido grabar. {error}") from error
    if overflowed:
        raise VoiceError("El micrófono perdió muestras. Vuelve a intentarlo.")
    if not pcm or (end_after_speech and not heard_voice):
        return b""
    wav = BytesIO()
    with wave.open(wav, "wb") as writer:
        writer.setparams((channels, PCM_BYTES, rate, 0, "NONE", "not compressed"))
        writer.writeframes(pcm)
    return wav.getvalue()


def play_wav(
    path: Path,
    device: int | None,
    *,
    stop: Event | None = None,
    ready: Callable[[], None] | None = None,
) -> None:
    _play_wav(str(path), device, path.name, stop=stop, ready=ready)


def play_wav_bytes(
    data: bytes,
    device: int | None,
    *,
    stop: Event | None = None,
    ready: Callable[[], None] | None = None,
) -> None:
    # Play a remote reply from memory with the same PCM constraints as local clips.
    _play_wav(BytesIO(data), device, "la respuesta", stop=stop, ready=ready)


def play_pcm_stream(
    chunks: Iterator[bytes],
    device: int | None,
    stop: Event,
    ready: Callable[[], None],
) -> None:
    sd = voice_module("sounddevice")
    pending = bytearray()
    # Buffer 240 ms before starting output to absorb uneven network arrivals.
    while len(pending) < CUE_RATE * PCM_BYTES * 240 // 1000 and not stop.is_set():
        data = next(chunks, None)
        if data is None:
            break
        pending.extend(data)
    if stop.is_set():
        return
    if not pending:
        raise VoiceError("El VPS no devolvió audio.")
    try:
        with sd.RawOutputStream(
            device=device, samplerate=CUE_RATE, channels=1, dtype=PCM_FORMAT
        ) as output:
            ready()
            for block in chain((pending,), chunks):
                if stop.is_set():
                    output.abort()
                    return
                if len(block) % PCM_BYTES or output.write(block):
                    raise VoiceError("La reproducción en directo perdió muestras.")
            if stop.is_set():
                output.abort()
    except (ValueError, sd.PortAudioError) as error:
        raise VoiceError(f"No se ha podido reproducir la respuesta. {error}") from error


def _play_wav(
    source: str | BytesIO,
    device: int | None,
    name: str,
    *,
    stop: Event | None,
    ready: Callable[[], None] | None,
) -> None:
    if stop is not None and stop.is_set():
        return
    sd = voice_module("sounddevice")
    try:
        with wave.open(source, "rb") as wav:
            if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (
                1,
                2,
                CUE_RATE,
            ):
                raise VoiceError(
                    "El banco requiere WAV PCM de 16 bits, mono, a 24 kHz."
                )
            remaining = wav.getnframes()
            if not remaining:
                raise VoiceError("El WAV está vacío.")
            with sd.RawOutputStream(
                device=device, samplerate=CUE_RATE, channels=1, dtype=PCM_FORMAT
            ) as output:
                if ready is not None:
                    ready()
                while remaining:
                    # Check between small writes so local replies can stop mid-clip.
                    if stop is not None and stop.is_set():
                        output.abort()
                        return
                    frames = min(remaining, 4096)
                    data = wav.readframes(frames)
                    if len(data) != frames * PCM_BYTES:
                        raise VoiceError("El WAV está incompleto.")
                    if output.write(data):
                        raise VoiceError("La salida de audio perdió muestras.")
                    remaining -= frames
                if stop is not None and stop.is_set():
                    output.abort()
    except (OSError, EOFError, ValueError, wave.Error, sd.PortAudioError) as error:
        raise VoiceError(f"No se ha podido reproducir {name}. {error}") from error


def model_ready(path: Path) -> bool:
    return all(
        (path / name).is_file() and (path / name).stat().st_size for name in MODEL_FILES
    )


def provision_model(name: str, models: Path) -> Path:
    whisper = voice_module("faster_whisper")
    destination = models / name
    try:
        whisper.download_model(
            name,
            output_dir=str(destination),
            revision=MODEL_REVISIONS[name],
            use_auth_token=False,
        )
    except Exception as error:
        raise VoiceError(
            f"No se ha podido descargar el modelo {name}. {error}"
        ) from error
    if not model_ready(destination):
        raise VoiceError(f"La descarga del modelo {name} está incompleta.")
    return destination


def decode_wav(audio: Path | bytes, *, max_seconds: int | None = None) -> Any:
    av = voice_module("av")
    numpy = voice_module("numpy")
    source = str(audio) if isinstance(audio, Path) else BytesIO(audio)
    resampler = av.audio.resampler.AudioResampler(
        format="s16", layout="mono", rate=WHISPER_RATE
    )
    try:
        with av.open(source, mode="r") as container:
            if not container.streams.audio:
                raise VoiceError("El WAV no contiene una pista de audio.")
            # Flush buffered samples after decoding the final frame.
            chunks = []
            total = 0
            for frame in chain(container.decode(audio=0), (None,)):
                for output in resampler.resample(frame):
                    total += output.samples
                    if max_seconds is not None and total > max_seconds * WHISPER_RATE:
                        raise VoiceError("La nota de voz supera la duración permitida.")
                    chunks.append(output.to_ndarray())
    except av.FFmpegError as error:
        raise VoiceError(f"No se ha podido leer el WAV. {error}") from error
    if not chunks:
        return numpy.empty(0, dtype=numpy.float32)
    return numpy.concatenate(chunks, axis=None, dtype=numpy.float32) / 32768.0


def recognizer(
    path: Path, *, max_seconds: int | None = None
) -> Callable[[Path | bytes], str]:
    if not model_ready(path):
        raise VoiceError(
            f"Falta el modelo en {path}. Ejecuta `python -m mole model fetch`."
        )
    whisper = voice_module("faster_whisper")
    try:
        model = whisper.WhisperModel(
            str(path), device="cpu", compute_type="int8", local_files_only=True
        )
    except (OSError, RuntimeError, ValueError) as error:
        raise VoiceError(f"No se ha podido cargar el modelo local. {error}") from error

    def transcribe(audio: Path | bytes) -> str:
        try:
            # Faster Whisper 1.2.1's file decoder uses an option removed in PyAV 19.
            samples = (
                decode_wav(audio)
                if max_seconds is None
                else decode_wav(audio, max_seconds=max_seconds)
            )
            if not samples.size:
                return ""
            # Silero removes non-speech before decoding in Spanish.
            # The small model benefits from extra speech padding and app-specific vocabulary.
            use_small = path.name == "small"
            segments, _ = model.transcribe(
                samples,
                language="es",
                task="transcribe",
                vad_filter=True,
                beam_size=5 if use_small else 3,
                vad_parameters={"speech_pad_ms": 650} if use_small else None,
                hotwords="M.O.L.E. OpenClaw FastAPI Google Calendar Langfuse Visual Studio Code"
                if use_small
                else None,
            )
            return " ".join(segment.text.strip() for segment in segments).strip()
        except (OSError, RuntimeError, ValueError) as error:
            raise VoiceError(
                f"No se ha podido transcribir el audio. {error}"
            ) from error

    return transcribe
