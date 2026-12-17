"""Local detection of a standalone Spanish wake phrase during a voice session."""

import json
from collections.abc import Callable
from hashlib import sha256
from importlib import import_module
from io import BytesIO
from pathlib import Path, PurePosixPath
from queue import Empty, Full, Queue
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic
from typing import Any
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile

from .local_audio import PCM_FORMAT, input_format, voice_module
from .voice import VoiceError

PHRASE = "oye mole"
WORDS = PHRASE.split()
MODEL_NAME = "vosk-model-small-es-0.42"
MODEL_URL = f"https://alphacephei.com/vosk/models/{MODEL_NAME}.zip"
MODEL_SHA256 = "09b239888f633ef2f0b4e09736e3d9936acfd810bc65d53fad45261762c6511f"
MODEL_SIZE = 39_817_833
MODEL_FILES = ("am/final.mdl", "conf/model.conf", "graph/HCLr.fst", "graph/Gr.fst")
GRAMMAR = json.dumps(
    [
        PHRASE,
        "hola mole",
        "hoy mole",
        "oye móvil",
        "oye",
        "mole",
        "abre la calculadora",
        "[unk]",
    ],
    ensure_ascii=False,
)
WAKE_CAPTURE_SECONDS = 5


def model_ready(path: Path) -> bool:
    return all((path / name).is_file() for name in MODEL_FILES)


def fetch_model(root: Path) -> Path:
    destination = root / MODEL_NAME
    if model_ready(destination):
        return destination
    if destination.exists():
        raise VoiceError(
            "Hay un modelo de activación incompleto. Renombra su carpeta antes de descargarlo."
        )
    try:
        with urlopen(MODEL_URL, timeout=20) as response:
            data = response.read(MODEL_SIZE + 1)
        if len(data) != MODEL_SIZE or sha256(data).hexdigest() != MODEL_SHA256:
            raise VoiceError("La descarga del modelo no coincide con su SHA-256.")
        root.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=root) as work, ZipFile(BytesIO(data)) as archive:
            for name in archive.namelist():
                member = PurePosixPath(name)
                if (
                    not member.parts
                    or member.parts[0] != MODEL_NAME
                    or ".." in member.parts
                    or "\\" in name
                    or ":" in name
                ):
                    raise VoiceError("El archivo contiene rutas de modelo no válidas.")
            archive.extractall(work)
            source = Path(work) / MODEL_NAME
            if not model_ready(source):
                raise VoiceError("Faltan archivos en el modelo descargado.")
            # Publish the complete model in one rename and leave an existing model intact.
            try:
                source.rename(destination)
            except OSError:
                if not model_ready(destination):
                    raise
    except (OSError, ValueError, BadZipFile) as error:
        raise VoiceError(
            f"No se pudo preparar el modelo de activación. {error}"
        ) from error
    return destination


def matches_wake(result: str) -> bool:
    data = json.loads(result)
    if not isinstance(data, dict) or data.get("text") != PHRASE:
        return False
    words = data.get("result")
    if not isinstance(words, list) or len(words) != 2:
        return False
    if not all(
        isinstance(entry, dict)
        and entry.get("word") == word
        and isinstance(entry.get("conf"), (float, int))
        and entry["conf"] >= 0.85
        for word, entry in zip(WORDS, words, strict=True)
    ):
        return False
    # Keep two words heard far apart from forming one activation.
    first_end, second_start = words[0].get("end"), words[1].get("start")
    return (
        isinstance(first_end, (float, int))
        and isinstance(second_start, (float, int))
        and 0 <= second_start - first_end <= 0.55
    )


class Detector:
    def __init__(self, recognizer: Any) -> None:
        self._recognizer = recognizer

    def feed(self, pcm: bytes) -> bool:
        # Partial recognition can contain only the prefix of a longer phrase.
        return bool(self._recognizer.AcceptWaveform(pcm)) and matches_wake(
            self._recognizer.Result()
        )


def detector_factory(root: Path) -> Callable[[int], Detector]:
    path = root / MODEL_NAME
    sdk: Any = None
    model: Any = None

    def create(rate: int) -> Detector:
        nonlocal sdk, model
        if not model_ready(path):
            raise VoiceError(
                "Falta el modelo de activación. Ejecuta `python -m mole wake fetch`."
            )
        if sdk is None:
            try:
                sdk = import_module("vosk")
            except (ImportError, OSError) as error:
                raise VoiceError(
                    "Falta Vosk. Ejecuta `uv sync --locked --extra voice --extra wake`."
                ) from error
            sdk.SetLogLevel(-1)
        try:
            if model is None:
                loaded = sdk.Model(model_path=str(path))
                if any(loaded.vosk_model_find_word(word) < 0 for word in WORDS):
                    raise VoiceError(
                        "El vocabulario del modelo no contiene la frase de activación."
                    )
                model = loaded
            implementation = sdk.KaldiRecognizer(model, rate, GRAMMAR)
            implementation.SetWords(True)
        except (ValueError, RuntimeError) as error:
            raise VoiceError("No se pudo iniciar el detector de activación.") from error
        return Detector(implementation)

    return create


def wake_listener(root: Path, device: int | None) -> Callable[[Event, Event], bool]:
    create = detector_factory(root)

    def listen(stop: Event, opened: Event) -> bool:
        if stop.is_set():
            return False
        rate, channels = input_format(device)
        if channels != 1 or not 16_000 <= rate <= 96_000:
            raise VoiceError(
                "La activación necesita una entrada mono entre 16 y 96 kHz."
            )
        detector = create(rate)
        if stop.is_set():
            return False
        sd = voice_module("sounddevice")
        blocks: Queue[bytes] = Queue(maxsize=10)
        overflowed = Event()

        def receive(indata: Any, _frames: int, _timing: Any, status: Any) -> None:
            if stop.is_set() or overflowed.is_set():
                return
            if status.input_overflow:
                overflowed.set()
                return
            try:
                blocks.put_nowait(bytes(indata))
            except Full:
                overflowed.set()

        try:
            with sd.RawInputStream(
                device=device,
                samplerate=rate,
                channels=1,
                dtype=PCM_FORMAT,
                blocksize=rate // 10,
                callback=receive,
            ) as stream:
                opened.set()
                last_block = monotonic()
                while not stop.is_set() and not overflowed.is_set():
                    try:
                        chunk = blocks.get(timeout=0.05)
                    except Empty:
                        if not stop.is_set() and (
                            not stream.active or monotonic() - last_block > 1.5
                        ):
                            raise VoiceError(
                                "El micrófono dejó de enviar datos de activación."
                            )
                        continue
                    last_block = monotonic()
                    if detector.feed(chunk):
                        # The stream context is closed before the UI can act on this return.
                        return not stop.is_set() and not overflowed.is_set()
        except (ValueError, sd.PortAudioError) as error:
            raise VoiceError(
                "No se puede abrir el micrófono para la activación."
            ) from error
        if overflowed.is_set() and not stop.is_set():
            raise VoiceError("La detección ha perdido muestras del micrófono.")
        return False

    return listen
