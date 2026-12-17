"""Local voice commands for M.O.L.E."""

import argparse
import json
import sys
from pathlib import Path

from . import local_audio
from .assets import bank_asset
from .telemetry import DEFAULT_LOG, configure, metrics_arguments
from .timers import Timers
from .voice import SpokenReply, VoiceError

ROOT = Path(__file__).resolve().parents[1]


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(
        description="Diagnóstico y motor de voz local de M.O.L.E."
    )
    cli.add_argument("--models-dir", type=Path, default=ROOT / "models" / "voice")
    cli.add_argument("--wake-models-dir", type=Path, default=ROOT / "models" / "wake")
    cli.add_argument("--audio-dir", type=Path, default=ROOT / "assets" / "audio")
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("devices", help="Lista de dispositivos y sus IDs.")
    doctor = commands.add_parser(
        "doctor", help="Comprueba formatos y archivos sin grabar."
    )
    doctor.add_argument("--input-device", type=int)
    doctor.add_argument("--output-device", type=int)
    model = commands.add_parser(
        "model", help="Descarga explícita de un modelo público."
    )
    model.add_argument("operation", choices=("fetch",))
    file = commands.add_parser("transcribe", help="Transcribe un WAV local en español.")
    file.add_argument("wav", type=Path)
    talk = commands.add_parser(
        "talk", help="Abre la ventana para mantener pulsado y hablar."
    )
    talk.add_argument("--input-device", type=int)
    talk.add_argument("--output-device", type=int)
    metrics_arguments(talk)
    talk.add_argument(
        "--commands",
        action="store_true",
        help="Ejecuta comandos locales tras transcribir.",
    )
    talk.add_argument(
        "--remote-notes",
        action="store_true",
        help="Habilita el resumen de notas a través del VPS.",
    )
    talk.add_argument(
        "--remote-speech",
        action="store_true",
        help="Genera respuestas habladas en el VPS.",
    )
    talk.add_argument(
        "--remote-calendar", action="store_true", help="Habilita Google Calendar."
    )
    talk.add_argument(
        "--remote-research", action="store_true", help="Habilita la investigación web."
    )
    talk.add_argument(
        "--remote-interpretation",
        action="store_true",
        help="Interpreta variantes de comandos en el VPS.",
    )
    talk.add_argument(
        "--cue", action="store_true", help="Reproduce listen_end después de grabar."
    )
    for subcommand in (doctor, model, file, talk):
        subcommand.add_argument(
            "--model",
            choices=local_audio.MODEL_REVISIONS,
            default=None if subcommand is talk else "base",
        )
    play = commands.add_parser("play", help="Reproduce un clip existente del banco.")
    play.add_argument("bank", choices=("sfx", "voice"))
    play.add_argument("clip")
    play.add_argument("--output-device", type=int)
    talk.add_argument(
        "--wake",
        action="store_true",
        help="Escucha «Oye, Mole» al abrir la ventana.",
    )
    talk.add_argument(
        "--prepare-models",
        action="store_true",
        help="Prepara los modelos públicos fijados si faltan.",
    )
    wake = commands.add_parser("wake", help="Prepara o evalúa el detector local.")
    wake_commands = wake.add_subparsers(dest="operation", required=True)
    wake_commands.add_parser("fetch", help="Descarga el modelo público de activación.")
    evaluate = wake_commands.add_parser(
        "evaluate", help="Evalúa un manifiesto de WAV locales etiquetados."
    )
    evaluate.add_argument("manifest", type=Path)
    return cli


def doctor(args: argparse.Namespace) -> int:
    ready = local_audio.model_ready(args.models_dir / args.model)
    print(
        f"Modelo {args.model}: {'archivos presentes' if ready else 'pendiente de descarga'}"
    )
    try:
        rate, channels = local_audio.input_format(args.input_device)
        print(f"Entrada: PCM de 16 bits, {rate} Hz, {channels} canal(es).")
    except VoiceError as error:
        ready = False
        print(error)
    try:
        local_audio.check_output(args.output_device)
        print("Salida: WAV PCM mono de 16 bits a 24 kHz.")
    except VoiceError as error:
        ready = False
        print(error)
    return 0 if ready else 1


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        match args.command:
            case "devices":
                print(
                    local_audio.device_list()
                    or "No hay dispositivos de audio disponibles."
                )
            case "doctor":
                return doctor(args)
            case "model":
                print(local_audio.provision_model(args.model, args.models_dir))
            case "play":
                local_audio.play_wav(
                    bank_asset(args.audio_dir, args.bank, args.clip), args.output_device
                )
            case "transcribe":
                if args.wav.suffix.lower() != ".wav" or not args.wav.is_file():
                    raise VoiceError("Indica la ruta de un archivo WAV local.")
                text = local_audio.recognizer(args.models_dir / args.model)(args.wav)
                print(text or "No he detectado voz.")
            case "wake":
                if args.operation == "fetch":
                    from .wake import fetch_model

                    print(fetch_model(args.wake_models_dir))
                else:
                    from .wake_eval import evaluate_manifest

                    report = evaluate_manifest(args.manifest, args.wake_models_dir)
                    print(json.dumps(report, ensure_ascii=False, indent=2))
                    return int(bool(report["mismatched_cases"]))
            case "talk":
                try:
                    import tkinter as tk

                    from .ptt import WakeMode, show_ptt
                except ImportError as error:
                    raise VoiceError(
                        "Se necesita una instalación de Python con Tk."
                    ) from error
                local_audio.input_format(args.input_device)
                model_name = args.model or "small"
                voice_path = args.models_dir / model_name
                try:
                    if args.prepare_models and not local_audio.model_ready(voice_path):
                        print(f"Preparando el modelo de voz {model_name}…", flush=True)
                        local_audio.provision_model(model_name, args.models_dir)
                    transcribe = local_audio.recognizer(voice_path)
                except VoiceError:
                    base_path = args.models_dir / "base"
                    if args.model is not None or not local_audio.model_ready(base_path):
                        raise
                    # Previously provisioned laptops can still start offline.
                    print(
                        "Modelo small no disponible. Usando el modelo base local.",
                        file=sys.stderr,
                    )
                    model_name = "base"
                    transcribe = local_audio.recognizer(base_path)
                transcribe_approval = None
                base_path = args.models_dir / "base"
                if model_name == "small" and local_audio.model_ready(base_path):
                    # Preserve the measured baseline for one-word approvals when available.
                    try:
                        transcribe_approval = local_audio.recognizer(base_path)
                    except VoiceError:
                        pass
                cue = (
                    bank_asset(args.audio_dir, "sfx", "listen_end")
                    if args.cue
                    else None
                )
                if cue is not None:
                    local_audio.check_output(args.output_device)
                respond = None
                respond_confirmation = None
                timers = None
                timer_notice = None
                if (
                    args.commands
                    or args.remote_notes
                    or args.remote_speech
                    or args.remote_calendar
                    or args.remote_research
                    or args.remote_interpretation
                ):
                    from .commands.calendar import FastApiCalendar
                    from .commands.contracts import Reply
                    from .commands.engine import CommandEngine, CommandSession
                    from .commands.interpretation import FastApiClassifier
                    from .commands.notes import FastApiNotes
                    from .commands.research import FastApiResearch
                    from .commands.speech import FastApiSpeech
                    from .commands.voice_bridge import present_reply, voice_responder
                    from .commands.windows import WindowsDesktop

                    timers = Timers()
                    speech = (
                        FastApiSpeech.from_environment().play_stream
                        if args.remote_speech
                        else None
                    )

                    def announce_timer(number: int) -> SpokenReply:
                        return present_reply(
                            Reply(
                                f"Ha terminado el temporizador {number}.",
                                "timer.finished",
                            ),
                            args.audio_dir,
                            args.output_device,
                            defer_playback=True,
                            stream=speech,
                        )

                    timer_notice = announce_timer
                    session = CommandSession(
                        CommandEngine(
                            WindowsDesktop(),
                            notes=FastApiNotes.from_environment()
                            if args.remote_notes
                            else None,
                            timers=timers,
                            calendar=FastApiCalendar.from_environment()
                            if args.remote_calendar
                            else None,
                            research=FastApiResearch.from_environment()
                            if args.remote_research
                            else None,
                            classifier=FastApiClassifier.from_environment()
                            if args.remote_interpretation
                            else None,
                        )
                    )
                    respond = voice_responder(
                        session,
                        args.audio_dir,
                        args.output_device,
                        stream=speech,
                        defer_playback=True,
                    )
                    respond_confirmation = voice_responder(
                        session,
                        args.audio_dir,
                        args.output_device,
                        stream=speech,
                        defer_playback=True,
                        confirmation_only=True,
                    )
                wake_mode = None
                if args.wake:
                    from . import wake as wake_audio

                    enabled = True
                    if args.prepare_models and not wake_audio.model_ready(
                        args.wake_models_dir / wake_audio.MODEL_NAME
                    ):
                        print("Preparando el modelo para «Oye, Mole»…", flush=True)
                        try:
                            wake_audio.fetch_model(args.wake_models_dir)
                        except VoiceError as error:
                            # A wake model failure still permits manual capture.
                            enabled = False
                            print(
                                f"{error} Puedes pulsar para hablar.", file=sys.stderr
                            )
                    if enabled:
                        wake_clip = None
                        try:
                            wake_clip = bank_asset(
                                args.audio_dir, "sfx", "listen_start"
                            )
                        except VoiceError:
                            pass
                        wake_mode = WakeMode(
                            wake_audio.wake_listener(
                                args.wake_models_dir, args.input_device
                            ),
                            lambda release, opened: local_audio.record_wav(
                                args.input_device,
                                release,
                                opened,
                                seconds=wake_audio.WAKE_CAPTURE_SECONDS,
                            ),
                            (
                                lambda: local_audio.play_wav(
                                    wake_clip, args.output_device
                                )
                            )
                            if wake_clip is not None
                            else None,
                        )
                recorder, flush = configure(
                    DEFAULT_LOG if args.metrics or args.langfuse else None,
                    args.langfuse,
                    kind="voice",
                    model=model_name,
                )
                try:
                    show_ptt(
                        lambda release, opened: local_audio.record_wav(
                            args.input_device, release, opened
                        ),
                        transcribe,
                        (lambda: local_audio.play_wav(cue, args.output_device))
                        if cue is not None
                        else None,
                        respond=respond,
                        respond_confirmation=respond_confirmation,
                        record_answer=lambda release, opened: local_audio.record_wav(
                            args.input_device, release, opened, end_after_speech=True
                        ),
                        transcribe_approval=transcribe_approval,
                        recorder=recorder,
                        wake=wake_mode,
                        timers=timers,
                        timer_notice=timer_notice,
                    )
                except tk.TclError as error:
                    raise VoiceError(
                        f"No se puede abrir la ventana de voz. {error}"
                    ) from error
                finally:
                    if flush is not None:
                        flush()
    except (VoiceError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
