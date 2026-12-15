"""Machine-local voice bank metadata, WAV verification and activation."""

import hashlib
import io
import json
import re
import wave
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

LANGUAGE = "es-ES"
RATE = 24_000
PART = re.compile(r"[a-z0-9_]+")
CLIP_ID = re.compile(r"[a-z0-9_]+(?:\.[a-z0-9_]+)*")


def load_catalog(path: Path) -> dict[str, dict[str, str]]:
    catalog = json.loads(path.read_text(encoding="utf-8"))
    if catalog["language"] != LANGUAGE:
        raise ValueError(f"Expected a {LANGUAGE} catalogue")
    clips: dict[str, dict[str, str]] = {}
    for item in catalog["clips"]:
        clip_id = item["id"]
        category = item["category"]
        if (
            not CLIP_ID.fullmatch(clip_id)
            or not PART.fullmatch(category)
            or clip_id in clips
            or not item["text"].strip()
        ):
            raise ValueError(f"Invalid or duplicate catalogue clip: {clip_id}")
        clips[clip_id] = {
            "id": clip_id,
            "text": item["text"],
            "category": category,
            "pack": item["pack"],
            "register": item.get("register", "neutral"),
            "path": f"{LANGUAGE}/{category}/{clip_id}.wav",
        }
    if not clips:
        raise ValueError("The catalogue is empty")
    return clips


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".part")
    temporary.write_bytes(data)
    temporary.replace(path)


def wav_duration(data: bytes) -> float:
    with wave.open(io.BytesIO(data), "rb") as clip:
        if (clip.getnchannels(), clip.getsampwidth(), clip.getframerate()) != (
            1,
            2,
            RATE,
        ):
            raise ValueError("Expected mono, 16-bit, 24 kHz PCM")
        frames = clip.getnframes()
        if not frames or len(clip.readframes(frames)) != 2 * frames:
            raise ValueError("The WAV is empty or truncated")
        return frames / RATE


def matches(root: Path, expected: dict[str, str], entry: Any) -> bool:
    if not isinstance(entry, dict) or any(
        entry.get(k) != v for k, v in expected.items()
    ):
        return False
    path = (root / expected["path"]).resolve()
    if not path.is_relative_to(root.resolve()):
        return False
    try:
        data = path.read_bytes()
        return hashlib.sha256(data).hexdigest() == entry.get("sha256") and wav_duration(
            data
        ) == entry.get("duration_seconds")
    except (OSError, EOFError, ValueError, wave.Error):
        return False


def load_manifest(root: Path) -> dict[str, Any]:
    return json.loads((root / "manifest.json").read_text(encoding="utf-8"))


def resume_bank(
    output: Path, catalog: dict[str, dict[str, str]], voice: dict[str, Any]
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "language": LANGUAGE,
        "voice": voice,
        "clips": {},
    }
    if (output / "manifest.json").exists():
        manifest = load_manifest(output)
        if manifest["voice"] != voice or manifest["clips"].keys() - catalog.keys():
            raise ValueError(
                "The staged bank belongs to a different catalogue or voice profile"
            )
    pending = [
        item
        for key, item in catalog.items()
        if not matches(output, item, manifest["clips"].get(key))
    ]
    print(
        f"{len(catalog) - len(pending)}/{len(catalog)} clips verified, {len(pending)} pending",
        flush=True,
    )
    return manifest, pending


def validate_clips(
    root: Path, catalog: dict[str, dict[str, str]], manifest: dict[str, Any]
) -> None:
    clips = manifest["clips"]
    if clips.keys() != catalog.keys():
        raise ValueError(f"Catalogue mismatch: {len(clips)}/{len(catalog)} IDs")
    invalid = [
        clip_id
        for clip_id, item in catalog.items()
        if not matches(root, item, clips[clip_id])
    ]
    if invalid:
        raise ValueError(f"Invalid WAV or metadata: {', '.join(invalid)}")
    if {path.relative_to(root).as_posix() for path in root.rglob("*.wav")} != {
        item["path"] for item in catalog.values()
    }:
        raise ValueError("Unexpected WAV files in the staged bank")
    print(f"Validated {len(clips)} WAV files", flush=True)


def record_clip(
    output: Path, manifest: dict[str, Any], entry: dict[str, str], data: bytes
) -> None:
    duration = wav_duration(data)
    atomic_write(output / entry["path"], data)
    manifest["clips"][entry["id"]] = {
        **entry,
        "duration_seconds": duration,
        "sha256": hashlib.sha256(data).hexdigest(),
        "generated_at": datetime.now(UTC).isoformat(),
    }
    serialized = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    atomic_write(output / "manifest.json", serialized.encode("utf-8"))


def install(staged: Path, live: Path, backup: Path) -> None:
    if not live.is_dir() or backup.exists() or staged.is_symlink() or live.is_symlink():
        raise ValueError(
            "Expected an existing live bank and an unused backup directory"
        )
    if len({staged.resolve(), live.resolve(), backup.resolve()}) != 3:
        raise ValueError("Staged, live and backup directories must be distinct")
    backup.parent.mkdir(parents=True, exist_ok=True)
    live.rename(backup)
    try:
        staged.rename(live)
    except OSError:
        backup.rename(live)
        raise
    print(f"Activated {live}; previous bank saved at {backup}", flush=True)
