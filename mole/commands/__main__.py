"""Text diagnostic entry point for the command engine."""

import argparse
import sys
from contextlib import nullcontext

from ..telemetry import DEFAULT_LOG, configure, metrics_arguments
from ..voice import VoiceError
from .contracts import Reply
from .engine import CommandEngine, CommandSession
from .notes import FastApiNotes
from .windows import WindowsDesktop


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Diagnóstico local de comandos de M.O.L.E."
    )
    parser.add_argument(
        "command", nargs="?", help="Comando único. Sin argumentos abre una sesión."
    )
    parser.add_argument("--remote-notes", action="store_true")
    metrics_arguments(parser)
    args = parser.parse_args(argv)
    try:
        notes = FastApiNotes.from_environment() if args.remote_notes else None
    except VoiceError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    session = CommandSession(CommandEngine(WindowsDesktop(), notes=notes))
    recorder, flush = configure(
        DEFAULT_LOG if args.metrics or args.langfuse else None,
        args.langfuse,
        kind="console",
    )

    def handle(text: str) -> Reply:
        with recorder.turn() if recorder is not None else nullcontext():
            return session.handle(text)

    try:
        if args.command is not None:
            reply = handle(args.command)
            print(reply.text)
            return int(reply.status != "ok")
        print("Escribe un comando. Pulsa Ctrl+C para terminar.")
        while True:
            reply = handle(input("M.O.L.E. > "))
            print(reply.text)
            if reply.close:
                return 0
    except EOFError:
        return 0
    except KeyboardInterrupt:
        print(file=sys.stderr)
        return 130
    finally:
        if flush is not None:
            flush()


if __name__ == "__main__":
    raise SystemExit(main())
