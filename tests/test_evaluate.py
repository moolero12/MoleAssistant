from pathlib import Path
from unittest.mock import Mock

import pytest

from mole import evaluate
from mole.evaluate import AudioCorpus, Corpus
from mole.voice import VoiceError


def test_versioned_command_corpus_has_no_unintended_effects() -> None:
    source = evaluate.ROOT / "benchmarks" / "commands.es-ES.json"
    corpus = Corpus.model_validate_json(source.read_bytes())
    report = evaluate.evaluate_commands(corpus)
    assert len({case.id for case in corpus.cases}) == len(corpus.cases)
    assert report["intent_accuracy"] == 1
    assert report["outcome_accuracy"] == 1
    assert report["unintended_effects"] == 0
    assert report["failed_cases"] == []


def test_audio_report_measures_word_and_intent_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "command.wav").touch()
    corpus = AudioCorpus.model_validate(
        {
            "version": 1,
            "cases": [
                {
                    "id": "sample",
                    "wav": "command.wav",
                    "expected_text": "Abre la calculadora.",
                    "intent": "open_app",
                }
            ],
        }
    )
    recognizer = Mock(return_value=Mock(return_value="Y abre la calculadora."))
    monkeypatch.setattr(evaluate.local_audio, "recognizer", recognizer)
    report = evaluate.evaluate_audio(corpus, tmp_path, tmp_path / "base")
    assert report["word_errors"] == 1
    assert report["word_error_rate"] == pytest.approx(1 / 3)
    assert report["intent_accuracy"] == 1
    assert report["mismatched_intents"] == []


def test_audio_evaluation_does_not_read_beyond_its_audio_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "audio"
    root.mkdir()
    (tmp_path / "private.wav").touch()
    corpus = AudioCorpus.model_validate(
        {
            "version": 1,
            "cases": [
                {
                    "id": "outside",
                    "wav": "../private.wav",
                    "expected_text": "",
                    "intent": None,
                }
            ],
        }
    )
    transcribe = Mock()
    monkeypatch.setattr(
        evaluate.local_audio, "recognizer", Mock(return_value=transcribe)
    )
    with pytest.raises(VoiceError, match="dentro del directorio"):
        evaluate.evaluate_audio(corpus, root, root / "base")
    transcribe.assert_not_called()


def test_missing_reply_audio_preserves_confirmation_instructions() -> None:
    corpus = Corpus.model_validate(
        {
            "version": 1,
            "cases": [
                {
                    "id": "confirmation",
                    "category": "missing_audio",
                    "setup": "missing_audio",
                    "steps": [
                        {
                            "text": "Cierra el asistente",
                            "intent": "shutdown",
                            "status": "confirm",
                            "effect": None,
                        }
                    ],
                }
            ],
        }
    )
    report = evaluate.evaluate_commands(corpus)
    assert report["outcome_accuracy"] == 1
    assert report["failed_cases"] == []


def test_effect_mismatch_counts_against_outcome_accuracy() -> None:
    corpus = Corpus.model_validate(
        {
            "version": 1,
            "cases": [
                {
                    "id": "wrong-effect",
                    "category": "expected",
                    "setup": "normal",
                    "steps": [
                        {
                            "text": "Abre la calculadora",
                            "intent": "open_app",
                            "status": "ok",
                            "effect": "open_app:browser",
                        }
                    ],
                }
            ],
        }
    )
    report = evaluate.evaluate_commands(corpus)
    assert report["outcome_accuracy"] == 0
    assert report["unintended_effects"] == 1
    assert report["failed_cases"] == ["wrong-effect"]


def test_acoustic_intent_mismatch_exits_with_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        '{"version": 1, "cases": [{"id": "sample", "wav": "sample.wav", "expected_text": "Hola", "intent": "greet"}]}',
        encoding="utf-8",
    )
    report = Mock(
        return_value={"mode": "offline-audio", "mismatched_intents": ["sample"]}
    )
    monkeypatch.setattr(evaluate, "evaluate_audio", report)
    assert evaluate.main(["--wav-manifest", str(manifest)]) == 1
