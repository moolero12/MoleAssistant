"""Private FastAPI endpoint for Chatterbox speech on the VPS."""

import hmac
import json
import os
import re
import wave
from collections import OrderedDict
from collections.abc import Callable, Iterator
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from threading import Lock
from time import monotonic

from fastapi import FastAPI, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

MAX_BODY = 128 * 1024
MAX_TEXT = 16_000
MAX_MODEL_SEGMENT = 320
MAX_RENDER_SECONDS = 450
MAX_WAV = 16 * 1024 * 1024
MAX_CACHED_WAV = 2 * 1024 * 1024
MAX_CACHE_ENTRIES = 24
CACHE_TTL_SECONDS = 600
PROFILE = {"exaggeration": 0.4, "temperature": 0.65, "cfg_weight": 0.5}


class SpeechService:
    def __init__(self, render: Callable[[str], bytes]) -> None:
        self._render = render
        self._lock = Lock()
        self._cache: OrderedDict[bytes, tuple[float, bytes]] = OrderedDict()

    def synthesize(self, text: str) -> bytes:
        if not self._lock.acquire(blocking=False):
            raise HTTPException(503, "Speech engine busy")
        try:
            key = sha256(text.encode()).digest()
            now = monotonic()
            for expired in [
                k for k, (deadline, _) in self._cache.items() if deadline <= now
            ]:
                del self._cache[expired]
            if cached := self._cache.get(key):
                self._cache.move_to_end(key)
                return cached[1]
            try:
                audio = self._render(text)
            except Exception:  # noqa: BLE001
                # Do not expose engine exceptions, which may contain the input text.
                raise HTTPException(503, "Speech synthesis failed") from None
            if not audio or len(audio) > MAX_WAV:
                raise HTTPException(503, "Invalid audio output")
            if len(audio) <= MAX_CACHED_WAV:
                self._cache[key] = (monotonic() + CACHE_TTL_SECONDS, audio)
                if len(self._cache) > MAX_CACHE_ENTRIES:
                    self._cache.popitem(last=False)
            return audio
        finally:
            self._lock.release()


def model_segments(text: str) -> Iterator[str]:
    # Keep ordinary replies whole. Protect the model's token budget for long text.
    remaining = " ".join(text.split())
    while len(remaining) > MAX_MODEL_SEGMENT:
        head = remaining[: MAX_MODEL_SEGMENT + 1]
        boundaries = [match.end() for match in re.finditer(r"[.!?]\s", head)]
        split = (
            boundaries[-1]
            if boundaries and boundaries[-1] >= MAX_MODEL_SEGMENT // 2
            else head.rfind(" ")
        )
        if split <= 0:
            split = MAX_MODEL_SEGMENT
        yield remaining[:split].strip()
        remaining = remaining[split:].lstrip()
    if remaining:
        yield remaining


def chatterbox_renderer(models: Path) -> Callable[[str], bytes]:
    model = None

    def render(text: str) -> bytes:
        nonlocal model
        import numpy as np
        import torch
        from chatterbox.tts import ChatterboxTTS

        if model is None:
            torch.set_num_threads(2)
            torch.set_num_interop_threads(1)
            engine = ChatterboxTTS.from_local(str(models), "cpu")
            engine.prepare_conditionals(
                str(models / "mole-authorized-reference.wav"),
                exaggeration=PROFILE["exaggeration"],
            )
            model = engine

        deadline = monotonic() + MAX_RENDER_SECONDS
        buffer = BytesIO()
        with wave.open(buffer, "wb") as clip:
            clip.setparams((1, 2, model.sr, 0, "NONE", "not compressed"))
            for index, segment in enumerate(model_segments(text)):
                if monotonic() >= deadline:
                    raise TimeoutError("Speech deadline exceeded")
                torch.manual_seed(1234)
                tensor = model.generate(segment, language_id="es", **PROFILE)
                audio = tensor.flatten().float().detach().cpu().numpy()
                if (
                    not audio.size
                    or not np.isfinite(audio).all()
                    or np.max(np.abs(audio)) < 0.001
                ):
                    raise ValueError("Invalid waveform")
                if index:
                    clip.writeframes(bytes(model.sr // 2))
                clip.writeframes(
                    (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2").tobytes()
                )
                if buffer.tell() > MAX_WAV or monotonic() >= deadline:
                    raise ValueError("Speech exceeds the output budget")
        return buffer.getvalue()

    return render


def build_app(token: str, render: Callable[[str], bytes]) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    service = SpeechService(render)
    expected = f"Bearer {token}".encode()

    @app.post("/voz")
    async def speak(request: Request) -> Response:
        supplied = request.headers.get("authorization", "").encode()
        if not hmac.compare_digest(supplied, expected):
            raise HTTPException(401, "Unauthorized")
        if (
            request.headers.get("content-type", "").split(";", 1)[0].strip()
            != "application/json"
        ):
            raise HTTPException(415, "Expected JSON")
        body = bytearray()
        async for part in request.stream():
            if len(body) + len(part) > MAX_BODY:
                raise HTTPException(413, "Body too large")
            body.extend(part)
        try:
            payload = json.loads(body)
        except (ValueError, RecursionError):
            raise HTTPException(400, "Invalid JSON") from None
        text = payload.get("texto") if isinstance(payload, dict) else None
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT:
            raise HTTPException(422, "Invalid speech text")
        try:
            text.encode("utf-8")
        except UnicodeError:
            raise HTTPException(422, "Invalid speech text") from None
        audio = await run_in_threadpool(service.synthesize, text.strip())
        return Response(
            audio, media_type="audio/wav", headers={"Cache-Control": "no-store"}
        )

    return app


def create_app() -> FastAPI:
    credential = Path(os.environ["CREDENTIALS_DIRECTORY"]) / "api-token"
    token = credential.read_text(encoding="ascii").strip()
    if not token.isalnum():
        raise ValueError("Invalid speech service credential")
    return build_app(token, chatterbox_renderer(Path(os.environ["MOLE_SPEECH_MODELS"])))
