"""Verify a bot token and provision a one-use private chat pairing code."""

import getpass
import os
import pwd
import subprocess
import sys
from pathlib import Path
from time import time

from mole.telegram_api import Telegram, TelegramError
from mole.telegram_bot import State

TOKEN = Path("/etc/mole-telegram/bot-token")
STATE = Path("/var/lib/mole-telegram")


def main() -> None:
    if os.geteuid() != 0:
        raise ValueError("Ejecuta este asistente como administrador del VPS.")
    owner = pwd.getpwnam("mole-telegram")
    STATE.mkdir(mode=0o700, exist_ok=True)
    os.chown(STATE, owner.pw_uid, owner.pw_gid)
    state = State(STATE)
    if state.owner is not None:
        raise ValueError("El bot ya tiene un chat privado vinculado.")
    if not TOKEN.exists() and not sys.stdin.isatty():
        raise ValueError("Abre el asistente en una terminal con ssh -t.")
    token = (
        TOKEN.read_text(encoding="ascii").strip()
        if TOKEN.exists()
        else getpass.getpass("Token de BotFather: ").strip()
    )
    telegram = Telegram(token)
    name = telegram.identity()
    if telegram.has_webhook():
        raise ValueError("Ese bot ya usa un webhook. Crea un bot aparte para M.O.L.E.")
    TOKEN.parent.mkdir(mode=0o700, exist_ok=True)
    if not TOKEN.exists():
        fd = os.open(TOKEN, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as file:
            file.write(token + "\n")
    code = state.new_code(time())
    os.chown(STATE / "pair.json", owner.pw_uid, owner.pw_gid)
    subprocess.run(["systemctl", "enable", "--now", "mole-telegram"], check=True)
    print(f"Abre https://t.me/{name}?start={code} y pulsa Iniciar.")
    print("El enlace de vinculación caduca en quince minutos.")


if __name__ == "__main__":
    try:
        main()
    except TelegramError:
        raise SystemExit(
            "Telegram no ha podido validar el token. Compruébalo en BotFather."
        ) from None
    except (OSError, TypeError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(str(error)) from None
