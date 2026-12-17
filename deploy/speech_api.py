"""Private speech API. PCM is streamed and old clients can still request WAV."""

import hmac
import json
import os
import re
import wave
from collections.abc import AsyncIterator, Callable, Generator, Iterator
from io import BytesIO
from pathlib import Path
from threading import Event, Lock
from time import monotonic

from anyio import CancelScope
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from starlette.types import Receive, Scope, Send

MAX_BODY = 128 * 1024
MAX_TEXT = 16_000
MAX_PCM = 16 * 1024 * 1024 - 44
MAX_RENDER_SECONDS = 180
RATE = 24_000
PCM = "audio/pcm; rate=24000; channels=1; format=s16le"
HEADERS = {"Cache-Control": "no-store"}
PRODUCT_ACRONYM = re.compile(
    r"(?<!\w)(?i:M\.[ \t]*O\.[ \t]*L\.[ \t]*E)\b"
    r"(?:\.(?=[.,;:!?]|[ \t]+[a-záéíóúüñ]))?"
)
Renderer = Callable[[str, Event], Generator[bytes, None, None]]


def pocket_renderer(config: Path, reference: Path) -> Renderer:
    import torch
    from pocket_tts import TTSModel

    # Load the approved clone once. Production uses local weights and WAV only.
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    model = TTSModel.load_model(config=str(config))
    if model.sample_rate != RATE:
        raise ValueError("Unexpected speech sample rate")
    voice = model.get_state_for_audio_prompt(reference)

    def render(text: str, stop: Event) -> Generator[bytes, None, None]:
        chunks = model.generate_audio_stream(voice, text, stop=stop)
        try:
            for chunk in chunks:
                if not chunk.isfinite().all():
                    raise ValueError("Invalid PCM samples")
                yield (
                    (chunk.clamp(-1, 1) * 32767)
                    .short()
                    .numpy()
                    .astype("<i2", copy=False)
                    .tobytes()
                )
        finally:
            stop.set()
            chunks.close()

    return render


def checked_chunks(source: Iterator[bytes]) -> Iterator[bytes]:
    deadline = monotonic() + MAX_RENDER_SECONDS
    total = 0
    for block in source:
        total += len(block)
        if not block or len(block) % 2 or total > MAX_PCM or monotonic() >= deadline:
            raise ValueError("Invalid speech stream")
        yield block
    if not total:
        raise ValueError("Empty speech stream")


class PcmResponse(StreamingResponse):
    def __init__(self, source: Generator[bytes, None, None], stop: Event, lock: Lock):
        self._source, self._stop, self._lock = source, stop, lock
        super().__init__(self._frames(), media_type=PCM, headers=HEADERS)

    async def _frames(self) -> AsyncIterator[bytes]:
        chunks = checked_chunks(self._source)
        try:
            while (block := await run_in_threadpool(next, chunks, None)) is not None:
                yield block
        except Exception:  # noqa: BLE001
            # Abort HTTP framing so the client detects an incomplete stream.
            raise RuntimeError("Speech stream interrupted") from None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._stop.set()
            # Disconnects must release the exclusive model slot.
            with CancelScope(shield=True):
                try:
                    await run_in_threadpool(self._source.close)
                finally:
                    self._lock.release()


def wav_reply(render: Renderer, text: str) -> bytes:
    stop = Event()
    source = render(text, stop)
    try:
        memory = BytesIO()
        with wave.open(memory, "wb") as wav:
            wav.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            for block in checked_chunks(source):
                wav.writeframesraw(block)
        return memory.getvalue()
    finally:
        stop.set()
        source.close()


def build_app(token: str, render: Renderer) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    lock = Lock()
    expected = f"Bearer {token}".encode()

    async def speech_request(request: Request) -> str:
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
        # Pronounce the brand as a word in both streaming and WAV responses.
        return PRODUCT_ACRONYM.sub("Mole", text.strip())

    @app.post("/voz/stream")
    async def stream(request: Request) -> Response:
        text = await speech_request(request)
        if not lock.acquire(blocking=False):
            raise HTTPException(503, "Speech engine busy")
        stop = Event()
        return PcmResponse(render(text, stop), stop, lock)

    @app.post("/voz")
    async def speak(request: Request) -> Response:
        text = await speech_request(request)
        if not lock.acquire(blocking=False):
            raise HTTPException(503, "Speech engine busy")
        try:
            audio = await run_in_threadpool(wav_reply, render, text)
        except Exception:  # noqa: BLE001
            raise HTTPException(503, "Speech synthesis failed") from None
        finally:
            lock.release()
        return Response(audio, media_type="audio/wav", headers=HEADERS)

    return app


def create_app() -> FastAPI:
    credential = Path(os.environ["CREDENTIALS_DIRECTORY"]) / "api-token"
    token = credential.read_text(encoding="ascii").strip()
    if not token.isascii() or not token.isalnum():
        raise ValueError("Invalid speech service credential")
    models = Path(os.environ["MOLE_SPEECH_MODELS"])
    return build_app(
        token,
        pocket_renderer(
            models / "spanish.yaml", models / "mole-authorized-reference.wav"
        ),
    )
