"""Client for private, on-demand Spanish speech over the SSH forward."""

import json
import os
import re
from collections.abc import Iterator
from http.client import HTTPException
from textwrap import wrap
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from ..telemetry import Outcome, Phase, phase
from ..voice import VoiceError
from .notes import NoRedirect

ENDPOINT = "http://127.0.0.1:18891/voz"
MAX_SEGMENT = 160
MAX_WAV_BYTES = 2 * 1024 * 1024


def speech_segments(text: str) -> Iterator[str]:
    # Keep natural pauses where possible and bound each synthesis request.
    text = re.sub(r"(?m)^\s*(?:#{1,6}\s+|[-*]\s+)", "", text)
    text = text.replace("**", "").replace("`", "")
    for paragraph in re.split(r"\n+", text):
        for sentence in re.split(r"(?<=[.!?])\s+", paragraph):
            yield from wrap(sentence.strip(), MAX_SEGMENT, break_on_hyphens=False)


class FastApiSpeech:
    def __init__(self, token: str) -> None:
        self._token = token
        self._http = build_opener(ProxyHandler({}), NoRedirect())

    def __call__(self, text: str) -> Iterator[bytes]:
        for segment in speech_segments(text):
            yield self._synthesize(segment)

    def _synthesize(self, text: str) -> bytes:
        request = Request(
            ENDPOINT,
            data=json.dumps({"texto": text}, ensure_ascii=False).encode(),
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
                "Accept": "audio/wav",
            },
            method="POST",
        )
        with phase(Phase.SYNTHESIS) as synthesis:
            try:
                with self._http.open(request, timeout=100) as response:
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

    @classmethod
    def from_environment(cls) -> "FastApiSpeech":
        token = os.environ.get("MOLE_API_TOKEN", "")
        if not token or not token.isascii() or not token.isalnum():
            raise VoiceError("Falta un token válido para generar voz en el VPS.")
        return cls(token)
