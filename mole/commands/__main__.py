"""Text diagnostic entry point for the command engine."""

import argparse
import sys

from .engine import CommandEngine, CommandSession
from .windows import WindowsDesktop


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Diagnóstico local de comandos de M.O.L.E."
    )
    parser.add_argument(
        "command", nargs="?", help="Comando único. Sin argumentos abre una sesión."
    )
    args = parser.parse_args(argv)
    session = CommandSession(CommandEngine(WindowsDesktop()))
    if args.command is not None:
        reply = session.handle(args.command)
        print(reply.text)
        return int(reply.status != "ok")
    try:
        print("Escribe un comando. Pulsa Ctrl+C para terminar.")
        while True:
            reply = session.handle(input("M.O.L.E. > "))
            print(reply.text)
            if reply.close:
                return 0
    except EOFError:
        return 0
    except KeyboardInterrupt:
        print(file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
