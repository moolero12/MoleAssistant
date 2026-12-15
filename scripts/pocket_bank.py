"""Regenerate the local voice bank with the VPS Pocket TTS renderer."""

import argparse
import hashlib
import re
from importlib import import_module
from importlib.metadata import version
from pathlib import Path

from voice_bank import (
    LANGUAGE,
    install,
    load_catalog,
    load_manifest,
    record_clip,
    resume_bank,
    validate_clips,
)

MODEL = "kyutai/pocket-tts"
REVISION = "3e82814a68665eec246ff649b14c71331f955c06"
VERSION = "4.0.1"


def checksum(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def validate(root: Path, catalog: dict[str, dict[str, str]]) -> None:
    manifest = load_manifest(root)
    voice = manifest["voice"]
    if (
        manifest["language"] != LANGUAGE
        or voice["provider"] != "Pocket TTS"
        or voice["model"] != MODEL
        or voice["revision"] != REVISION
        or voice["version"] != VERSION
        or not all(
            re.fullmatch(r"[a-f0-9]{64}", voice[key])
            for key in ("config_sha256", "reference_sha256")
        )
    ):
        raise ValueError("Unexpected Pocket TTS voice profile")
    validate_clips(root, catalog, manifest)


def generate(output: Path, catalog: dict[str, dict[str, str]], models: Path) -> None:
    config = models / "spanish.yaml"
    reference = models / "mole-authorized-reference.wav"
    manifest, pending = resume_bank(
        output,
        catalog,
        {
            "provider": "Pocket TTS",
            "model": MODEL,
            "revision": REVISION,
            "version": VERSION,
            "config_sha256": checksum(config),
            "reference_sha256": checksum(reference),
        },
    )
    if not pending:
        return

    # Import the installed speech API so offline clips and live replies share the renderer.
    if version("pocket-tts") != VERSION:
        raise ValueError(f"Expected Pocket TTS {VERSION}")
    service = import_module("speech_api")
    render = service.pocket_renderer(config, reference)
    for index, entry in enumerate(pending, len(catalog) - len(pending) + 1):
        record_clip(output, manifest, entry, service.wav_reply(render, entry["text"]))
        print(f"{index}/{len(catalog)} {entry['id']}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--models", type=Path)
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
        if args.models is None:
            parser.error("generation requires --models")
        generate(args.output, catalog, args.models)
        validate(args.output, catalog)


if __name__ == "__main__":
    main()
