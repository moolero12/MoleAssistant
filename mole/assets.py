"""Resolve local sound cues and speech clips from the installed audio bank."""

import json
import re
from pathlib import Path

from .voice import VoiceError


def bank_asset(audio_root: Path, bank: str, clip_id: str) -> Path:
    if not re.fullmatch(r"[a-z0-9_]+(?:\.[a-z0-9_]+)*", clip_id):
        raise VoiceError("El ID del clip no tiene un formato válido.")
    root = (audio_root / bank).resolve()
    if bank == "sfx":
        relative = f"{clip_id}.wav"
    elif bank == "voice":
        try:
            manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
            relative = manifest["clips"][clip_id]["path"]
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise VoiceError(
                f"No se encuentra {clip_id} en el manifiesto de voz."
            ) from error
    else:
        raise VoiceError("Banco de audio desconocido.")
    if not isinstance(relative, str):
        raise VoiceError(f"La ruta de {clip_id} no es válida.")
    # Resolve symlinks before accepting a path from the machine-local manifest.
    path = (root / relative).resolve()
    if (
        not path.is_relative_to(root)
        or path.suffix.lower() != ".wav"
        or not path.is_file()
    ):
        raise VoiceError(f"No se encuentra un WAV válido para {clip_id} en el banco.")
    return path
