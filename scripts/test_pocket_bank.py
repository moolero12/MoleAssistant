import io
import wave
from pathlib import Path
from unittest.mock import Mock

import pocket_bank
import pytest
from voice_bank import load_manifest


def test_pocket_bank_uses_shared_renderer_and_resumes_verified_clips(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = tmp_path / "models"
    models.mkdir()
    config = models / "spanish.yaml"
    reference = models / "mole-authorized-reference.wav"
    config.write_text("test config", encoding="utf-8")
    reference.write_bytes(b"voice reference")
    output = tmp_path / "staging"
    clip = {
        "id": "startup.ready",
        "text": "Mole en línea.",
        "path": "es-ES/startup/startup.ready.wav",
    }
    catalog = {clip["id"]: clip}
    audio = io.BytesIO()
    with wave.open(audio, "wb") as wav:
        wav.setparams((1, 2, 24_000, 0, "NONE", "not compressed"))
        wav.writeframes(b"\x01\x00" * 240)

    service = Mock()
    service.wav_reply.return_value = audio.getvalue()
    monkeypatch.setattr(pocket_bank, "import_module", lambda _: service)
    monkeypatch.setattr(pocket_bank, "version", lambda _: pocket_bank.VERSION)

    pocket_bank.generate(output, catalog, models)
    pocket_bank.generate(output, catalog, models)

    service.pocket_renderer.assert_called_once_with(config, reference)
    service.wav_reply.assert_called_once_with(
        service.pocket_renderer.return_value, clip["text"]
    )
    pocket_bank.validate(output, catalog)
    assert load_manifest(output)["voice"]["provider"] == "Pocket TTS"

    reference.write_bytes(b"different voice reference")
    with pytest.raises(ValueError, match="different catalogue or voice profile"):
        pocket_bank.generate(output, catalog, models)
