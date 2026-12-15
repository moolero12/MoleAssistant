"""Generate and validate the machine-local MOLE speech bank with Chatterbox es-ES."""

import argparse
import hashlib
import io
import json
import re
import wave
from datetime import UTC, datetime
from importlib import import_module
from pathlib import Path
from typing import Any

LANGUAGE = "es-ES"
MODEL = "ResembleAI/Chatterbox-Multilingual-es-es"
REVISION = "7262b364e3222ba9446c9289e7485eadc47ed902"
PROFILE = {"exaggeration": 0.4, "temperature": 0.65, "cfg_weight": 0.5}
SEED = 1234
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


def validate(root: Path, catalog: dict[str, dict[str, str]]) -> None:
    manifest = load_manifest(root)
    voice = manifest["voice"]
    if (
        manifest["language"] != LANGUAGE
        or voice["model"] != MODEL
        or voice["revision"] != REVISION
        or voice["settings"] != PROFILE
        or voice["seed"] != SEED
        or not re.fullmatch(r"[a-f0-9]{64}", voice["reference_sha256"])
    ):
        raise ValueError("Unexpected Chatterbox model or voice profile")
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


def generate(
    output: Path, catalog: dict[str, dict[str, str]], models: Path, reference: Path
) -> None:
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "language": LANGUAGE,
        "voice": {
            "provider": "Chatterbox",
            "model": MODEL,
            "revision": REVISION,
            "profile": "A",
            "settings": PROFILE,
            "seed": SEED,
            "reference_sha256": hashlib.sha256(reference.read_bytes()).hexdigest(),
        },
        "clips": {},
    }
    manifest_path = output / "manifest.json"
    if manifest_path.exists():
        saved = load_manifest(output)
        if (
            saved["voice"] != manifest["voice"]
            or saved["clips"].keys() - catalog.keys()
        ):
            raise ValueError(
                "The staged bank belongs to a different catalogue or voice profile"
            )
        manifest = saved
    clips = manifest["clips"]
    pending = [
        item
        for key, item in catalog.items()
        if not matches(output, item, clips.get(key))
    ]
    print(
        f"{len(catalog) - len(pending)}/{len(catalog)} clips verified, {len(pending)} pending",
        flush=True,
    )
    if not pending:
        return

    # Keep inference libraries and model weights on the generation host.
    np = import_module("numpy")
    torch = import_module("torch")
    sdk = import_module("chatterbox.tts")
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    model = sdk.ChatterboxTTS.from_local(str(models), "cpu")
    model.prepare_conditionals(str(reference), exaggeration=PROFILE["exaggeration"])
    if model.sr != RATE:
        raise ValueError(f"Unexpected model sampling rate: {model.sr}")

    for index, entry in enumerate(pending, len(catalog) - len(pending) + 1):
        clip_id = entry["id"]
        # A per-clip seed preserves delivery across interrupted runs.
        torch.manual_seed(SEED)
        tensor = model.generate(entry["text"], language_id="es", **PROFILE)
        audio = tensor.flatten().float().detach().cpu().numpy()
        if (
            not audio.size
            or not np.isfinite(audio).all()
            or np.max(np.abs(audio)) < 0.001
        ):
            raise ValueError(f"Invalid audio for {clip_id}")
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as clip:
            clip.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
            clip.writeframes(pcm.tobytes())
        data = buffer.getvalue()
        duration = wav_duration(data)
        atomic_write(output / entry["path"], data)
        clips[clip_id] = {
            **entry,
            "duration_seconds": duration,
            "sha256": hashlib.sha256(data).hexdigest(),
            "generated_at": datetime.now(UTC).isoformat(),
        }
        serialized = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
        atomic_write(manifest_path, serialized.encode("utf-8"))
        print(f"{index}/{len(catalog)} {clip_id}", flush=True)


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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--models", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--validate", action="store_true")
    parser.add_argument("--install", type=Path, metavar="LIVE_BANK")
    parser.add_argument("--backup", type=Path)
    args = parser.parse_args()
    catalog = load_catalog(args.catalog)
    if args.install is not None:
        if args.backup is None:
            parser.error("--install requires --backup")
        validate(args.output, catalog)
        install(args.output, args.install, args.backup)
    elif args.validate:
        validate(args.output, catalog)
    else:
        if args.models is None or args.reference is None:
            parser.error("generation requires --models and --reference")
        generate(args.output, catalog, args.models, args.reference)
        validate(args.output, catalog)


if __name__ == "__main__":
    main()
