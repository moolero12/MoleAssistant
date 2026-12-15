"""Client for private, on-demand Spanish speech over the SSH forward."""

import json
import os
import re
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from http.client import HTTPException, HTTPResponse
from itertools import chain
from threading import Event
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from ..local_audio import play_pcm_stream
from ..telemetry import Outcome, Phase, phase
from ..voice import VoiceError
from .notes import NoRedirect

ENDPOINT = "http://127.0.0.1:18891/voz"
MAX_WAV_BYTES = 16 * 1024 * 1024
PCM_MEDIA_TYPE = "audio/pcm; rate=24000; channels=1; format=s16le"
PCM_BLOCK_BYTES = 3840


def speech_text(text: str) -> str:
    # Keep paragraph breaks for the synthesizer while stripping visible Markdown.
    text = re.sub(r"(?m)^\s*(?:#{1,6}\s+|[-*]\s+)", "", text)
    return text.replace("**", "").replace("`", "").strip()


def _pcm_chunks(response: HTTPResponse, stop: Event) -> Iterator[bytes]:
    total = 0
    while not stop.is_set():
        # HTTP can split audio anywhere. Read complete PCM blocks.
        block = response.read(PCM_BLOCK_BYTES)
        if not block:
            return
        total += len(block)
        if total > MAX_WAV_BYTES or len(block) % 2:
            raise VoiceError("Flujo PCM incompleto o demasiado largo.")
        yield block


class FastApiSpeech:
    def __init__(self, token: str) -> None:
        self._token = token
        self._http = build_opener(ProxyHandler({}), NoRedirect())

    def _request(self, text: str, accept: str, endpoint: str) -> Request:
        return Request(
            endpoint,
            data=json.dumps({"texto": speech_text(text)}, ensure_ascii=False).encode(),
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
                "Accept": accept,
            },
            method="POST",
        )

    def __call__(self, text: str) -> bytes:
        request = self._request(text, "audio/wav", ENDPOINT)
        with phase(Phase.SYNTHESIS) as synthesis:
            try:
                with self._http.open(request, timeout=540) as response:
                    if response.headers.get_content_type() != "audio/wav":
                        raise VoiceError("El VPS no devolvió un WAV.")
                    data = response.read(MAX_WAV_BYTES + 1)
                    if not data or len(data) > MAX_WAV_BYTES:
                        raise VoiceError("Tamaño de audio no válido.")
                    return data
            except (OSError, HTTPException, VoiceError) as error:
                if isinstance(error, HTTPError):
                    error.close()
                synthesis.outcome = Outcome.ERROR
                raise VoiceError("No se pudo generar la voz en el VPS.") from None

    def play_stream(
        self, text: str, device: int | None, stop: Event, ready: Callable[[], None]
    ) -> None:
        request = self._request(text, PCM_MEDIA_TYPE, f"{ENDPOINT}/stream")
        try:
            with ExitStack() as stack:
                # Measure the first PCM block without counting local playback time.
                with phase(Phase.SYNTHESIS) as synthesis:
                    response = stack.enter_context(self._http.open(request, timeout=8))
                    if response.headers.get("Content-Type") != PCM_MEDIA_TYPE:
                        raise VoiceError("Formato de audio en directo no válido.")
                    chunks = _pcm_chunks(response, stop)
                    first = next(chunks, None)
                    if stop.is_set():
                        synthesis.outcome = Outcome.CANCELLED
                        return
                    if first is None:
                        raise VoiceError("El VPS no devolvió audio.")
                play_pcm_stream(chain((first,), chunks), device, stop, ready)
        except (OSError, HTTPException) as error:
            if isinstance(error, HTTPError):
                error.close()
            if not stop.is_set():
                raise VoiceError("Se interrumpió el audio del VPS.") from None

    @classmethod
    def from_environment(cls) -> "FastApiSpeech":
        token = os.environ.get("MOLE_API_TOKEN", "")
        if not token or not token.isascii() or not token.isalnum():
            raise VoiceError("Falta un token válido para generar voz en el VPS.")
        return cls(token)
