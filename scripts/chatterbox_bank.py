"""Generate and validate the machine-local MOLE speech bank with Chatterbox es-ES."""

import argparse
import hashlib
import io
import re
import wave
from importlib import import_module
from pathlib import Path

from voice_bank import (
    LANGUAGE,
    RATE,
    install,
    load_catalog,
    load_manifest,
    record_clip,
    resume_bank,
    validate_clips,
)

MODEL = "ResembleAI/Chatterbox-Multilingual-es-es"
REVISION = "7262b364e3222ba9446c9289e7485eadc47ed902"
PROFILE = {"exaggeration": 0.4, "temperature": 0.65, "cfg_weight": 0.5}
SEED = 1234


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
    validate_clips(root, catalog, manifest)


def generate(
    output: Path, catalog: dict[str, dict[str, str]], models: Path, reference: Path
) -> None:
    manifest, pending = resume_bank(
        output,
        catalog,
        {
            "provider": "Chatterbox",
            "model": MODEL,
            "revision": REVISION,
            "profile": "A",
            "settings": PROFILE,
            "seed": SEED,
            "reference_sha256": hashlib.sha256(reference.read_bytes()).hexdigest(),
        },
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
        record_clip(output, manifest, entry, data)
        print(f"{index}/{len(catalog)} {clip_id}", flush=True)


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
