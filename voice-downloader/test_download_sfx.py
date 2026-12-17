import json
import os
import unittest
import wave
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from unittest.mock import patch

import download_sfx
from download import APIError

VOICE_RATE = 24_000
SOURCE_RATE = 48_000


def stereo_effect():
    # The provider can return stereo PCM even when the requested output is WAV.
    buffer = BytesIO()
    with wave.open(buffer, "wb") as target:
        target.setparams((2, 2, SOURCE_RATE, 0, "NONE", "not compressed"))
        target.writeframes(pack("<hh", 1000, 2000) * SOURCE_RATE)
    return buffer.getvalue()


class CueDownloadTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.output = Path(directory.name)
        self.api = self.enterContext(
            patch.object(download_sfx, "ElevenLabs")
        ).return_value
        self.api.get_json.return_value = {
            "tier": "payg",
            "status": "active",
            "character_limit": 10_000,
            "character_count": 40,
        }
        self.api.request.return_value = (stereo_effect(), "sfx-request", "40")
        self.enterContext(
            patch.dict(os.environ, {"ELEVENLABS_API_KEY": "test-key"}, clear=True)
        )

    def run_cli(self, *args):
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            status = download_sfx.main(["--output", str(self.output), *args])
        return status, output.getvalue()

    def manifest(self):
        return json.loads((self.output / "manifest.json").read_text(encoding="utf-8"))

    def test_stereo_responses_become_playable_and_are_reused(self):
        status, output = self.run_cli("--execute")
        self.assertEqual(status, 0, output)
        first_request = self.api.request.call_args_list[0].args
        self.assertEqual(
            first_request[:2], ("POST", "/v1/sound-generation?output_format=wav_24000")
        )
        self.assertEqual(
            json.loads(first_request[2])["model_id"], "eleven_text_to_sound_v3"
        )
        self.assertEqual(self.api.request.call_count, 8)

        with wave.open(str(self.output / "listen_start.wav"), "rb") as wav:
            self.assertEqual(wav.getparams()[:4], (1, 2, VOICE_RATE, VOICE_RATE))
            self.assertEqual(wav.readframes(1), pack("<h", 1500))
        self.assertEqual(self.run_cli("--validate")[0], 0)
        self.assertEqual(self.run_cli("--execute")[0], 0)
        self.assertEqual(self.api.request.call_count, 8)
        self.assertEqual(len(self.manifest()["sounds"]), 8)

    def test_payg_cannot_use_prepaid_allowance_by_accident(self):
        self.api.get_json.return_value["character_count"] = 9000
        status, output = self.run_cli("--execute")
        self.assertEqual(status, 1)
        self.assertIn("Cuota incluida disponible", output)
        self.api.request.assert_not_called()

    def test_interrupted_publication_uses_saved_audio_without_second_post(self):
        with patch.object(
            download_sfx, "publish_cue", side_effect=OSError("interrupted")
        ):
            self.assertEqual(self.run_cli("--execute")[0], 1)
        self.assertEqual(self.api.request.call_count, 1)
        self.assertTrue((self.output / ".listen_start.received.wav").is_file())
        self.assertEqual(self.run_cli("--execute")[0], 0)
        self.assertEqual(self.api.request.call_count, 8)
        self.assertIsNone(self.manifest()["pending"])

    def test_uncertain_provider_failure_is_not_retried(self):
        self.api.request.side_effect = APIError(500, "failed-sfx")
        self.assertEqual(self.run_cli("--execute")[0], 1)
        status, output = self.run_cli("--execute")
        self.assertEqual(status, 1)
        self.assertIn("Resultado incierto para listen_start", output)
        self.assertEqual(self.api.request.call_count, 1)
