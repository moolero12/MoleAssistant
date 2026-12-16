from collections.abc import Callable
from pathlib import Path
from threading import Event
from unittest.mock import MagicMock, Mock, call

import pytest

from mole.commands.contracts import NotesSummary, Reply
from mole.commands.engine import CommandEngine, CommandSession
from mole.commands.speech import (
    PCM_BLOCK_BYTES,
    PCM_MEDIA_TYPE,
    FastApiSpeech,
    speech_text,
)
from mole.commands.voice_bridge import present_reply, voice_responder
from mole.voice import VoiceError


@pytest.mark.parametrize("started", [False, True])
def test_remaining_time_uses_local_prompt_only_if_remote_audio_has_not_started(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, started: bool
) -> None:
    path = tmp_path / "timer.remaining.wav"
    local = Mock()
    monkeypatch.setattr(
        "mole.commands.voice_bridge.bank_asset", Mock(return_value=path)
    )
    monkeypatch.setattr("mole.commands.voice_bridge.play_wav", local)

    def speech(
        text: str, device: int | None, stop: Event, ready: Callable[[], None]
    ) -> None:
        assert text == "Quedan 7 segundos."
        if started:
            ready()
        raise VoiceError("Conexión interrumpida")

    reply = present_reply(
        Reply(
            "Quedan 7 segundos.", "timer.remaining", speech_text="Quedan 7 segundos."
        ),
        tmp_path,
        None,
        defer_playback=True,
        stream=speech,
    )
    assert reply.stream is not None
    ready = Mock()
    stop = Event()
    if started:
        with pytest.raises(VoiceError, match="Conexión"):
            reply.stream(stop, ready)
        local.assert_not_called()
        ready.assert_called_once()
    else:
        reply.stream(stop, ready)
        local.assert_called_once_with(path, None, stop=stop, ready=ready)


def test_speech_text_removes_markdown_and_keeps_the_reply_together() -> None:
    assert speech_text("**Hola.**\n- Otra pregunta.") == "Hola.\n\nOtra pregunta."


def test_speech_text_reads_structured_agenda_in_spanish() -> None:
    assert speech_text(
        "## Agenda\n\n1. 17/12/2026 a las 09:30 · **Presentación**\n"
        "2. 18/12/2026 a las 01:15 · Revisión"
    ) == (
        "Agenda.\n"
        "diecisiete de diciembre de dos mil veintiséis a las nueve y media. Presentación.\n"
        "dieciocho de diciembre de dos mil veintiséis a la una y cuarto. Revisión."
    )


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        (
            "La presentación es el **17 de diciembre**.",
            "La presentación es el diecisiete de diciembre.",
        ),
        ("El 21 de enero de 2027.", "El veintiuno de enero de dos mil veintisiete."),
        (
            "El 31 de Diciembre del 1999.",
            "El treinta y uno de diciembre del mil novecientos noventa y nueve.",
        ),
        ("El 29 de febrero.", "El veintinueve de febrero."),
        ("El 31 de febrero.", "El treinta y uno de febrero."),
    ],
)
def test_speech_text_reads_dates_with_month_names(text: str, spoken: str) -> None:
    assert speech_text(text) == spoken


def test_speech_text_keeps_link_labels_and_expands_source_names() -> None:
    assert (
        speech_text(
            "## Siguiente paso\n- Consulta [las notas](https://example.com) en `decisiones.md`."
        )
        == "Siguiente paso.\nConsulta las notas en decisiones punto eme de."
    )


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("Apertura a las 09:00.", "Apertura a las nueve."),
        ("Cierre a las 23:59.", "Cierre a las once y cincuenta y nueve de la noche."),
        ("- **23:59:** Cierre", "once y cincuenta y nueve de la noche. Cierre."),
        ("- **09:00:** Apertura", "nueve. Apertura."),
        ("Reunión a las 13 : 15.", "Reunión a la una y cuarto de la tarde."),
        ("Cita a las 21:30 de la noche.", "Cita a las nueve y media de la noche."),
        ("A las 12:00.", "A las doce del mediodía."),
        ("A las 13:15.", "A la una y cuarto de la tarde."),
        ("Cambio de día a las 00:00.", "Cambio de día a las doce de la noche."),
    ],
)
def test_speech_text_reads_clock_times_and_list_labels(text: str, spoken: str) -> None:
    assert speech_text(text) == spoken


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        (
            "Quedan 1.250,50 €.",
            "Quedan mil doscientos cincuenta euros con cincuenta céntimos.",
        ),
        ("Pago de 0,01 €.", "Pago de un céntimo."),
        ("Subida de +87,5 %.", "Subida de más ochenta y siete coma cinco por ciento."),
        (
            "Temperatura: −2,05 °C.",
            "Temperatura: menos dos coma cero cinco grados Celsius.",
        ),
        (
            "Quedan 3.5 GB y 21 MB.",
            "Quedan tres coma cinco gigabytes y veintiún megabytes.",
        ),
        ("Recorrido de 1 km.", "Recorrido de un kilómetro."),
        ("Windows 11 y Python 3.12.", "Windows once y Python tres punto doce."),
        (
            "Quedan 27 tareas y 0,05 horas.",
            "Quedan veintisiete tareas y cero coma cero cinco horas.",
        ),
        (
            "La versión 0.121.3 corrige 105 fallos.",
            "La versión cero punto ciento veintiuno punto tres corrige ciento cinco fallos.",
        ),
        (
            "Resultado de −15 y código 007.",
            "Resultado de menos quince y código cero cero siete.",
        ),
        (
            "Vuelve a https://example.com/informe?clave=oculta.",
            "Vuelve a example punto com.",
        ),
    ],
)
def test_speech_text_reads_quantities_and_raw_links(text: str, spoken: str) -> None:
    assert speech_text(text) == spoken


def test_speech_text_reads_table_rows_with_their_column_labels() -> None:
    assert speech_text(
        "## Estado\n\n"
        "| Tarea | Avance |\n| --- | --- |\n"
        "| Demo | **87,5 %** |\n"
        "| Documentación | 100 % |\n\n"
        "Consulta [las notas](https://example.com)."
    ) == (
        "Estado.\nTarea: Demo. Avance: ochenta y siete coma cinco por ciento.\n"
        "Tarea: Documentación. Avance: cien por ciento.\n\nConsulta las notas."
    )


def test_local_clip_has_priority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clip = tmp_path / "reply.wav"
    monkeypatch.setattr(
        "mole.commands.voice_bridge.bank_asset", Mock(return_value=clip)
    )
    play = Mock()
    speech = Mock()
    monkeypatch.setattr("mole.commands.voice_bridge.play_wav", play)

    result = present_reply(Reply("Hola", "greeting.hello"), tmp_path, 3, speech)

    assert result.text == "Hola"
    play.assert_called_once_with(clip, 3)
    speech.assert_not_called()


def test_dynamic_reply_shows_text_first_and_plays_one_wav(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    actions = Mock()
    actions.speech.return_value = b"complete"
    monkeypatch.setattr(
        "mole.commands.voice_bridge.bank_asset", lambda *args: Path(args[-1])
    )
    monkeypatch.setattr("mole.commands.voice_bridge.play_wav", actions.clip)
    monkeypatch.setattr("mole.commands.voice_bridge.play_wav_bytes", actions.wav)

    result = present_reply(
        Reply("Resumen · OpenClaw\nFuentes: notas.md", None, speech_text="Contenido"),
        tmp_path,
        3,
        actions.speech,
        actions.report,
    )

    assert result.text.endswith("notas.md")
    assert actions.mock_calls == [
        call.report(result.text),
        call.clip(Path("processing.wait"), 3),
        call.speech("Contenido"),
        call.wav(b"complete", 3),
    ]


def test_notes_announces_wait_before_calling_provider(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    actions = Mock()
    actions.notes.summarize.return_value = NotesSummary(
        ruta="openclaw", resumen="Primera frase. Segunda frase.", fuentes=["notas.md"]
    )
    actions.speech.return_value = b"complete"
    monkeypatch.setattr(
        "mole.commands.voice_bridge.bank_asset", lambda *args: Path(args[-1])
    )
    monkeypatch.setattr("mole.commands.voice_bridge.play_wav", actions.clip)
    monkeypatch.setattr("mole.commands.voice_bridge.play_wav_bytes", actions.wav)

    session = CommandSession(CommandEngine(Mock(), notes=actions.notes))
    response = voice_responder(session, tmp_path, 3, actions.speech)(
        "Resume las notas del proyecto", actions.report
    )

    assert actions.mock_calls == [
        call.clip(Path("processing.wait"), 3),
        call.notes.summarize(),
        call.report(response.text),
        call.speech("Primera frase. Segunda frase."),
        call.wav(b"complete", 3),
    ]


def test_client_sends_the_full_text_in_one_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    http = Mock()
    response = http.open.return_value.__enter__ = Mock()
    http.open.return_value.__exit__ = Mock(return_value=False)
    response.return_value.headers.get_content_type.return_value = "audio/wav"
    response.return_value.read.return_value = b"complete"
    monkeypatch.setattr("mole.commands.speech.build_opener", Mock(return_value=http))

    assert FastApiSpeech("test-token")("Primera frase. Segunda frase.") == b"complete"

    http.open.assert_called_once()
    assert json.loads(http.open.call_args.args[0].data) == {
        "texto": "Primera frase. Segunda frase."
    }


def test_speech_failure_preserves_the_result_and_close_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths: list[str] = []

    def asset(_root: Path, _bank: str, clip: str) -> Path:
        paths.append(clip)
        if clip == "missing":
            raise VoiceError("Missing local clip")
        return tmp_path / f"{clip}.wav"

    monkeypatch.setattr("mole.commands.voice_bridge.bank_asset", asset)
    monkeypatch.setattr("mole.commands.voice_bridge.play_wav", Mock())
    speech = Mock(side_effect=VoiceError("Timeout"))

    result = present_reply(
        Reply("Hasta luego", "missing", close=True), tmp_path, None, speech
    )

    assert (
        result.close and result.text == "Hasta luego Audio de respuesta no disponible."
    )
    assert paths == ["missing", "processing.wait", "error.playback"]
    speech.assert_called_once_with("Hasta luego")


def test_empty_capture_speaks_from_the_bank_without_routing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = Mock()
    bank = Mock(return_value=tmp_path / "reply.wav")
    monkeypatch.setattr("mole.commands.voice_bridge.bank_asset", bank)
    monkeypatch.setattr("mole.commands.voice_bridge.play_wav", Mock())
    speech = Mock()

    assert (
        voice_responder(session, tmp_path, None, speech)("").text
        == "No he detectado voz."
    )

    session.handle.assert_not_called()
    speech.assert_not_called()
    bank.assert_called_once_with(tmp_path, "voice", "recognition.no_speech")


def test_http_timeout_is_reported_as_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http = Mock()
    http.open.side_effect = TimeoutError
    monkeypatch.setattr("mole.commands.speech.build_opener", Mock(return_value=http))

    with pytest.raises(VoiceError, match="generar la voz"):
        FastApiSpeech("test-token")("Hola.")


def test_stream_publishes_text_then_starts_playback_with_only_part_of_the_pcm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    actions = MagicMock()
    http = actions.http
    response = http.open.return_value.__enter__.return_value
    response.headers.get.return_value = PCM_MEDIA_TYPE
    block = bytes(PCM_BLOCK_BYTES)
    response.read.side_effect = [block, block, block, block, b""]
    output = actions.device.RawOutputStream.return_value.__enter__.return_value
    output.write.return_value = False
    monkeypatch.setattr("mole.commands.speech.build_opener", Mock(return_value=http))
    monkeypatch.setattr(
        "mole.local_audio.voice_module", Mock(return_value=actions.device)
    )

    outcome = present_reply(
        Reply("**Resumen**", None, speech_text="Contenido"),
        tmp_path,
        None,
        report=actions.report,
        defer_playback=True,
        stream=FastApiSpeech("test-token").play_stream,
    )
    assert actions.mock_calls == [call.report("**Resumen**")]
    assert outcome.stream is not None
    outcome.stream(Event(), actions.ready)
    assert http.open.call_args.args[0].full_url.endswith("/voz/stream")
    assert actions.mock_calls.index(call.ready()) < actions.mock_calls.index(
        call.device.RawOutputStream().__enter__().write(block)
    )
    assert output.write.call_args_list == [call(block * 3), call(block)]
    assert response.read.call_count == 5


def test_cancel_stream_during_playback_closes_http_without_consuming_the_reply(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http, device = MagicMock(), MagicMock()
    response = http.open.return_value.__enter__.return_value
    response.headers.get.return_value = PCM_MEDIA_TYPE
    response.read.return_value = bytes(PCM_BLOCK_BYTES)
    output = device.RawOutputStream.return_value.__enter__.return_value
    stop = Event()

    def write(_: bytes) -> bool:
        stop.set()
        return False

    output.write.side_effect = write
    monkeypatch.setattr("mole.commands.speech.build_opener", Mock(return_value=http))
    monkeypatch.setattr("mole.local_audio.voice_module", Mock(return_value=device))

    FastApiSpeech("test-token").play_stream("Hola", None, stop, lambda: None)

    assert response.read.call_count == 3
    output.abort.assert_called_once()
    http.open.return_value.__exit__.assert_called_once()


def test_greeting_prepares_the_local_clip_and_can_stop_during_playback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import wave

    clip = tmp_path / "greeting.hello.wav"
    with wave.open(str(clip), "wb") as wav:
        wav.setparams((1, 2, 24_000, 0, "NONE", "not compressed"))
        wav.writeframes(bytes(24_000 * 2))
    actions = MagicMock()
    stop = Event()
    speaker = actions.device.RawOutputStream.return_value.__enter__.return_value

    def write(_: bytes) -> bool:
        stop.set()
        return False

    speaker.write.side_effect = write
    monkeypatch.setattr(
        "mole.commands.voice_bridge.bank_asset", Mock(return_value=clip)
    )
    monkeypatch.setattr(
        "mole.local_audio.voice_module", Mock(return_value=actions.device)
    )
    respond = voice_responder(
        CommandSession(CommandEngine(Mock())),
        tmp_path,
        None,
        defer_playback=True,
        stream=actions.remote,
    )

    reply = respond("Hola", actions.report)

    assert actions.mock_calls == [call.report("Hola. ¿Qué necesitas?")]
    assert reply.stream is not None
    reply.stream(stop, actions.ready)
    speaker.write.assert_called_once()
    speaker.abort.assert_called_once()
    actions.ready.assert_called_once()
    actions.remote.assert_not_called()
