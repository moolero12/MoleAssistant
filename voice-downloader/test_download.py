import io
import json
import os
import tempfile
import unittest
import wave
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import download

VOICE = "TestVoice"
PREVIEW = download.Clip(download.PREVIEW_ID, "startup", "essential", "Mole en línea.")
SECOND = download.Clip("listening.ready", "listening", "essential", "Te escucho.")


def sample_wav(sample_rate=download.SAMPLE_RATE):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setparams((1, 2, sample_rate, 0, "NONE", "not compressed"))
        wav.writeframes(b"\x00\x01" * 240)
    return buffer.getvalue()


class FakeElevenLabs:
    def __init__(self):
        self.posts = []
        self.voice_checks = []
        self.quota = 10_000
        self.rate = 1
        self.failure = None
        self.audio = sample_wav()
        self.cost = None

    def check_account(self, voice_id):
        self.voice_checks.append(voice_id)
        return self.quota, self.rate

    def synthesize(self, clip, voice_id):
        self.posts.append((clip.id, voice_id))
        if self.failure:
            raise self.failure
        cost = self.cost if self.cost is not None else str(len(clip.text))
        return self.audio, f"request-{len(self.posts)}", cost


class DownloaderTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.output = self.root / "output"
        self.catalog = self.root / "catalog.json"
        self.catalog.write_text(
            json.dumps(
                {
                    "language": download.LANGUAGE,
                    "clips": [asdict(PREVIEW), asdict(SECOND)],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        self.api = FakeElevenLabs()

    def test_existing_chatterbox_bank_is_protected(self):
        self.output.mkdir()
        manifest = self.output / "manifest.json"
        payload = json.dumps(
            {
                "schema_version": 1,
                "language": download.LANGUAGE,
                "clips": {},
                "voice": {"provider": "Chatterbox"},
            }
        )
        manifest.write_text(payload, encoding="utf-8")

        result, diagnostics = self.run_cli("--validate")

        self.assertNotEqual(result, 0)
        self.assertIn("--output", diagnostics)
        self.assertFalse(self.api_created)
        self.assertEqual(manifest.read_text(encoding="utf-8"), payload)

    def run_cli(self, *args, answers=(), credentials=True, catalog=None):
        env = (
            {"ELEVENLABS_API_KEY": "test-key", "ELEVENLABS_VOICE_ID": VOICE}
            if credentials
            else {}
        )
        output = io.StringIO()
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(download, "ElevenLabs", return_value=self.api) as api,
            patch("builtins.input", side_effect=answers),
            redirect_stdout(output),
            redirect_stderr(output),
        ):
            result = download.main(
                [
                    "--catalog",
                    str(catalog or self.catalog),
                    "--output",
                    str(self.output),
                    *args,
                ]
            )
        self.api_created = api.call_count > 0
        return result, output.getvalue()

    def execute(self, *args, answers=("sí", "sí"), max_credits=100):
        return self.run_cli(
            "--execute", "--max-credits", str(max_credits), *args, answers=answers
        )

    def test_curated_catalog_counts_and_unique_lines(self):
        clips = download.load_catalog(download.ROOT / "catalog.es-ES.json")
        self.assertEqual(
            Counter(clip.pack for clip in clips.values()),
            {"essential": 68, "extended": 120, "future": 60},
        )
        self.assertEqual(len({clip.text for clip in clips.values()}), len(clips))
        self.assertTrue(
            all(
                clip.register == "sir"
                for clip in clips.values()
                if "señor" in clip.text
            )
        )

    def test_default_dry_run_needs_no_credentials_network_or_files(self):
        result, output = self.run_cli("--pack", "all", credentials=False)
        self.assertEqual(result, 0)
        self.assertIn("peticiones pendientes (2)", output)
        self.assertIn("25 caracteres pendientes", output)
        self.assertFalse(self.api_created)
        self.assertFalse(self.output.exists())

    def test_invalid_catalog_id_cannot_become_a_path(self):
        self.catalog.write_text(
            self.catalog.read_text(encoding="utf-8").replace(
                "listening.ready",
                "../bad.wav",
            ),
            encoding="utf-8",
        )
        result, output = self.run_cli(credentials=False)
        self.assertEqual(result, 1)
        self.assertIn("ID o categoría no válidos", output)
        self.assertFalse(self.output.exists())

    def test_limit_is_enforced_before_network_or_confirmation(self):
        result, output = self.execute(max_credits=24, answers=())
        self.assertEqual(result, 1)
        self.assertIn("superan --max-credits", output)
        self.assertFalse(self.api_created)

    def test_quota_and_account_specific_rate_are_checked_before_post(self):
        self.api.quota = 25
        self.api.rate = 2
        result, output = self.execute(answers=())
        self.assertEqual(result, 1)
        self.assertIn("50 créditos", output)
        self.assertEqual(self.api.voice_checks, [VOICE])
        self.assertEqual(self.api.posts, [])

    def test_a_negative_budget_confirmation_makes_no_posts(self):
        result, output = self.execute(answers=("no",))
        self.assertEqual(result, 0)
        self.assertIn("Descarga cancelada", output)
        self.assertEqual(self.api.posts, [])

    def test_preview_pause_and_resume_without_regenerating(self):
        result, output = self.execute(answers=("sí", "no"))
        self.assertEqual(result, 1)
        self.assertIn("Escucha la muestra", output)
        self.assertEqual(self.api.posts, [(PREVIEW.id, VOICE)])
        self.assertEqual(self.execute()[0], 0)
        self.assertEqual(self.api.posts, [(PREVIEW.id, VOICE), (SECOND.id, VOICE)])

        result, output = self.execute(answers=())
        self.assertEqual(result, 0)
        self.assertIn("peticiones pendientes (0)", output)
        self.assertFalse(self.api_created)
        result, output = self.run_cli("--validate", credentials=False)
        self.assertEqual(result, 0)
        self.assertIn("WAV válidos: 2/2", output)
        entry = download.Bank(self.output).state["clips"][PREVIEW.id]
        self.assertEqual(entry["model"], "eleven_v4")
        self.assertEqual(entry["voice_id"], VOICE)
        self.assertEqual(entry["character_cost"], 14)

    def test_validation_detects_truncation_and_changed_text(self):
        self.assertEqual(self.execute()[0], 0)
        bank = download.Bank(self.output)
        bank.clip_file(PREVIEW).write_bytes(sample_wav()[:-10])
        changed = download.Clip(
            SECOND.id, SECOND.category, SECOND.pack, "Estoy escuchando."
        )
        self.assertFalse(bank.current(changed, VOICE))
        result, output = self.run_cli("--validate", credentials=False)
        self.assertEqual(result, 1)
        self.assertIn("WAV válidos: 1/2", output)

    def test_invalid_api_audio_preserves_the_request_without_saving_a_wav(self):
        self.api.audio = sample_wav(sample_rate=44_100)
        result, output = self.execute()
        self.assertEqual(result, 1)
        self.assertIn("request-1", output)
        self.assertFalse((self.output / PREVIEW.path).exists())
        pending = download.Bank(self.output).state["pending"]
        assert pending is not None
        self.assertEqual(pending["clip"]["id"], PREVIEW.id)

    def test_unexpected_reported_cost_stops_after_saving_the_first_wav(self):
        self.api.cost = "15"
        result, output = self.execute(answers=("sí",))
        self.assertEqual(result, 1)
        self.assertIn("El WAV está guardado", output)
        self.assertEqual(self.api.posts, [(PREVIEW.id, VOICE)])
        self.assertTrue(download.Bank(self.output).current(PREVIEW, VOICE))

    def test_explicit_rejections_keep_no_pending_charge(self):
        for status in (401, 403, 429):
            with self.subTest(status=status):
                self.api.failure = download.APIError(status, "rejected")
                result, output = self.execute(answers=("sí",))
                self.assertEqual(result, 1)
                self.assertIn(f"HTTP {status}", output)
                self.assertIsNone(download.Bank(self.output).state["pending"])

    def test_timeout_and_server_failure_block_new_posts_until_reconciled(self):
        for failure in (
            download.DownloadError("Conexión interrumpida."),
            download.APIError(500, "server-failure"),
        ):
            with self.subTest(failure=failure):
                self.api.failure = failure
                self.assertEqual(self.execute(answers=("sí",))[0], 1)
                posted = len(self.api.posts)
                result, output = self.execute(answers=())
                self.assertEqual(result, 1)
                self.assertIn(f"Petición pendiente: {PREVIEW.id}", output)
                self.assertEqual(len(self.api.posts), posted)
                self.assertFalse(self.api_created)
                self.assertEqual(
                    self.run_cli("--clear-pending", answers=("sí",), credentials=False)[
                        0
                    ],
                    0,
                )
                self.assertIsNone(download.Bank(self.output).state["pending"])

    def test_import_of_recovered_wav_makes_no_post(self):
        bank = download.Bank(self.output)
        bank.begin(PREVIEW, VOICE)
        recovery = self.root / "from-history.wav"
        recovery.write_bytes(sample_wav())
        result, _ = self.run_cli(
            "--recover-wav", str(recovery), answers=("sí",), credentials=False
        )
        self.assertEqual(result, 0)
        self.assertFalse(self.api_created)
        self.assertTrue(download.Bank(self.output).current(PREVIEW, VOICE))

    def test_completed_file_is_recovered_if_the_last_manifest_write_failed(self):
        bank = download.Bank(self.output)
        bank.begin(PREVIEW, VOICE)
        with (
            patch.object(bank, "commit", side_effect=OSError("cannot commit")),
            self.assertRaises(OSError),
        ):
            bank.save_wav(PREVIEW, sample_wav(), 14, "request-1")

        result, output = self.execute("--clip", PREVIEW.id, answers=("sí",))
        self.assertEqual(result, 0)
        self.assertIn("Recuperado del intento anterior", output)
        self.assertFalse(self.api_created)
        self.assertEqual(self.api.posts, [])
        self.assertTrue(download.Bank(self.output).current(PREVIEW, VOICE))

    def test_only_one_writer_can_lock_the_bank(self):
        with (
            download.exclusive_output(self.output),
            self.assertRaises(download.DownloadError),
            download.exclusive_output(self.output),
        ):
            self.fail("A second writer acquired the lock.")
        with download.exclusive_output(self.output):
            self.assertTrue(self.output.is_dir())

    def test_full_catalog_can_be_downloaded_and_validated_with_a_fake_api(self):
        catalog = download.ROOT / "catalog.es-ES.json"
        result, output = self.run_cli(
            "--execute",
            "--max-credits",
            "10000",
            "--pack",
            "all",
            answers=("sí", "sí"),
            catalog=catalog,
        )
        self.assertEqual(result, 0, output)
        self.assertEqual(len(self.api.posts), 248)
        self.assertEqual(self.api.posts[0], (download.PREVIEW_ID, VOICE))
        self.assertEqual(len(list(self.output.rglob("*.wav"))), 248)
        result, output = self.run_cli("--validate", credentials=False, catalog=catalog)
        self.assertEqual(result, 0, output)
        self.assertIn("WAV válidos: 248/248", output)


class ApiTests(unittest.TestCase):
    def test_synthesis_sends_v4_and_requests_wav_through_https(self):
        with patch.object(download.http.client, "HTTPSConnection") as https:
            connection = https.return_value
            response = connection.getresponse.return_value
            response.status = 200
            response.getheader.side_effect = lambda name, default=None: {
                "request-id": "tts-1",
                "character-cost": "14",
            }.get(name, default)
            response.read.return_value = sample_wav()
            result = download.ElevenLabs("test-key").synthesize(PREVIEW, VOICE)

        https.assert_called_once_with(
            "api.elevenlabs.io", timeout=download.REQUEST_TIMEOUT
        )
        method, path = connection.request.call_args.args
        self.assertEqual(
            (method, path),
            ("POST", f"/v1/text-to-speech/{VOICE}?output_format=wav_24000"),
        )
        options = connection.request.call_args.kwargs
        self.assertEqual(options["headers"]["xi-api-key"], "test-key")
        self.assertEqual(
            json.loads(options["body"]), {"model_id": "eleven_v4", "text": PREVIEW.text}
        )
        self.assertEqual(result, (sample_wav(), "tts-1", "14"))
        connection.close.assert_called_once()

    def test_preflight_validates_voice_model_and_included_quota(self):
        api = download.ElevenLabs("test-key")
        with patch.object(
            api,
            "get_json",
            side_effect=[
                {"voice_id": VOICE, "sharing": None},
                [
                    {
                        "model_id": "eleven_v4",
                        "can_do_text_to_speech": True,
                        "model_rates": {"character_cost_multiplier": 1},
                    }
                ],
                {"character_limit": 1234, "character_count": 234},
            ],
        ) as get_json:
            self.assertEqual(api.check_account(VOICE), (1000, 1))
        self.assertEqual(
            [call.args[0] for call in get_json.call_args_list],
            [
                f"/v1/voices/{VOICE}",
                "/v1/models",
                "/v1/user/subscription",
            ],
        )


if __name__ == "__main__":
    unittest.main()
