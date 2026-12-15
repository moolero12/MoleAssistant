import hashlib
import io
import json
import wave
from pathlib import Path

import chatterbox_bank as bank
import pytest
from voice_bank import atomic_write

from mole.assets import bank_asset


@pytest.fixture
def staged_bank(tmp_path: Path) -> tuple[Path, dict[str, dict[str, str]]]:
    catalogue = tmp_path / "catalog.json"
    catalogue.write_text(
        json.dumps(
            {
                "language": "es-ES",
                "clips": [
                    {
                        "id": "startup.ready",
                        "text": "Mole en línea.",
                        "category": "startup",
                        "pack": "essential",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    clips = bank.load_catalog(catalogue)
    entry = clips["startup.ready"]
    output = tmp_path / "staged"
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as clip:
        clip.setparams((1, 2, bank.RATE, 0, "NONE", "not compressed"))
        clip.writeframes(b"\x01\x00" * 240)
    audio = buffer.getvalue()
    atomic_write(output / entry["path"], audio)
    manifest = {
        "language": bank.LANGUAGE,
        "voice": {
            "model": bank.MODEL,
            "revision": bank.REVISION,
            "settings": bank.PROFILE,
            "seed": bank.SEED,
            "reference_sha256": "a" * 64,
        },
        "clips": {
            entry["id"]: {
                **entry,
                "duration_seconds": 0.01,
                "sha256": hashlib.sha256(audio).hexdigest(),
            }
        },
    }
    atomic_write(output / "manifest.json", json.dumps(manifest).encode("utf-8"))
    return output, clips


def test_install_keeps_previous_bank(tmp_path: Path, staged_bank) -> None:
    output, clips = staged_bank
    live = tmp_path / "voice"
    live.mkdir()
    (live / "manifest.json").write_text("old", encoding="utf-8")
    backup = tmp_path / "backup"

    bank.validate(output, clips)
    bank.install(output, live, backup)

    assert (backup / "manifest.json").read_text(encoding="utf-8") == "old"
    bank.validate(live, clips)
    assert (
        bank_asset(tmp_path, "voice", "startup.ready")
        == live / clips["startup.ready"]["path"]
    )


def test_validation_rejects_bad_clip(staged_bank) -> None:
    output, clips = staged_bank
    atomic_write(output / clips["startup.ready"]["path"], b"bad audio")

    with pytest.raises(ValueError, match="startup.ready"):
        bank.validate(output, clips)


def test_install_rolls_back_if_staged_rename_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    live = tmp_path / "live"
    staged = tmp_path / "staged"
    backup = tmp_path / "backup"
    live.mkdir()
    staged.mkdir()
    rename = Path.rename

    def fail_staged_rename(path: Path, target: Path) -> Path:
        if path == staged:
            raise OSError("Bank is busy")
        return rename(path, target)

    monkeypatch.setattr(Path, "rename", fail_staged_rename)
    with pytest.raises(OSError, match="Bank is busy"):
        bank.install(staged, live, backup)

    assert live.is_dir()
    assert staged.is_dir()
    assert not backup.exists()
