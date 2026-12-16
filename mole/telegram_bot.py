"""Run M.O.L.E.'s existing command session in one authorized Telegram chat."""

import hashlib
import hmac
import json
import logging
import os
import secrets
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import sleep, time

from .chat_markdown import markdown_runs
from .commands.calendar import FastApiCalendar
from .commands.contracts import Reply
from .commands.engine import CommandEngine, CommandSession
from .commands.help_text import capability_help
from .commands.intents import normalize
from .commands.interpretation import FastApiClassifier
from .commands.notes import FastApiNotes
from .commands.research import FastApiResearch
from .local_audio import recognizer
from .telegram_api import MAX_VOICE_BYTES, Telegram, TelegramError
from .telemetry import (
    CLIENT_SPANS,
    LangfuseSink,
    Outcome,
    Phase,
    Recorder,
    finish_as,
    phase,
)
from .voice import VoiceError
from .vps_observability import service_client

LOG = logging.getLogger(__name__)
MAX_VOICE_SECONDS = 30
MAX_MESSAGE_AGE = 180
ALLOWED = frozenset(
    {
        "greet",
        "help",
        "summarize_notes",
        "research_web",
        "list_calendar_events",
        "prepare_calendar_event",
        "prepare_calendar_cancellation",
        "confirm_calendar_event",
    }
)
HELP = (
    "Soy M.O.L.E., un asistente con IA. Puedes escribirme o enviarme una nota de voz de hasta treinta segundos.\n\n"
    + "".join(run.text for run in markdown_runs(capability_help(ALLOWED).text)).strip()
)


@dataclass(frozen=True)
class Peer:
    chat_id: int
    user_id: int


def _read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(value, dict):
        raise TypeError("Invalid Telegram state")
    return value


def _save_json(path: Path, data: dict) -> None:
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as file:
        temporary = Path(file.name)
        try:
            json.dump(data, file)
            file.flush()
            os.fsync(file.fileno())
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class State:
    def __init__(self, root: Path) -> None:
        self._file = root / "state.json"
        self._pair = root / "pair.json"
        self._state = _read_json(self._file)
        self.offset = int(self._state.get("offset", 0))
        self.owner = (
            Peer(*self._state["owner"])
            if self._state.get("owner") is not None
            else None
        )

    def consume(self, update_id: int) -> bool:
        if update_id < self.offset:
            return False
        # A service restart must not replay a confirmation with side effects.
        next_offset = update_id + 1
        _save_json(self._file, self._state | {"offset": next_offset})
        self._state["offset"] = next_offset
        self.offset = next_offset
        return True

    def pair(self, peer: Peer, code: str, now: float) -> bool:
        if self.owner is not None or len(code) > 40:
            return False
        pending = _read_json(self._pair)
        expected, expires = pending.get("digest"), pending.get("expires")
        if (
            not isinstance(expected, str)
            or not isinstance(expires, (int, float))
            or expires < now
        ):
            return False
        digest = hashlib.sha256(code.encode()).hexdigest()
        if not hmac.compare_digest(digest, expected):
            return False
        owner = [peer.chat_id, peer.user_id]
        _save_json(self._file, self._state | {"owner": owner})
        self._state["owner"] = owner
        self.owner = peer
        self._pair.unlink(missing_ok=True)
        return True

    def new_code(self, now: float) -> str:
        if self.owner is not None:
            raise ValueError("This bot already has an authorized owner")
        code = secrets.token_urlsafe(18)
        _save_json(
            self._pair,
            {"digest": hashlib.sha256(code.encode()).hexdigest(), "expires": now + 900},
        )
        return code


def _peer(message: dict) -> Peer | None:
    chat, author = message.get("chat"), message.get("from")
    if not isinstance(chat, dict) or not isinstance(author, dict):
        return None
    chat_id, user_id = chat.get("id"), author.get("id")
    if (
        chat.get("type") == "private"
        and author.get("is_bot") is False
        and type(chat_id) is int
        and type(user_id) is int
        and chat_id > 0
        and user_id > 0
    ):
        return Peer(chat_id, user_id)
    return None


def chunks(text: str, limit: int = 2000) -> Iterator[str]:
    # 2,000 codepoints also fit Telegram's limit if all are UTF-16 surrogate pairs.
    while len(text) > limit:
        split = max(text.rfind("\n", 0, limit), text.rfind(" ", 0, limit))
        split = split if split > 0 else limit
        yield text[:split]
        text = text[split:].lstrip()
    if text:
        yield text


class Bot:
    def __init__(
        self,
        api: Telegram,
        state: State,
        handle: Callable[[str], Reply],
        transcribe: Callable[[bytes], str],
        clock: Callable[[], float] = time,
        transcribe_approval: Callable[[bytes], str] | None = None,
        expects_confirmation: Callable[[], bool] | None = None,
        recorder: Recorder | None = None,
    ) -> None:
        self.api = api
        self.state = state
        self.handle = handle
        self.transcribe = transcribe
        self.clock = clock
        self.transcribe_approval = transcribe_approval
        self.expects_confirmation = expects_confirmation
        self.recorder = recorder

    def process(self, update: dict) -> None:
        update_id = update.get("update_id")
        if (
            type(update_id) is not int
            or update_id < 0
            or not self.state.consume(update_id)
        ):
            return
        message = update.get("message")
        if not isinstance(message, dict):
            return
        stamp = message.get("date")
        now = self.clock()
        peer = _peer(message)
        if (
            peer is None
            or type(stamp) is not int
            or not now - MAX_MESSAGE_AGE <= stamp <= now + 15
        ):
            return
        text = message.get("text")
        if self.state.owner is None:
            if (
                isinstance(text, str)
                and text.startswith("/start ")
                and self.state.pair(peer, text[7:].strip(), now)
            ):
                self.api.send(peer.chat_id, HELP)
            return
        if peer != self.state.owner:
            return
        # Start telemetry only after Telegram's private owner check.
        with self.recorder.turn() if self.recorder is not None else nullcontext():
            self._reply(message, peer, text)

    def _reply(self, message: dict, peer: Peer, text: object) -> None:
        if not isinstance(text, str):
            text = self._transcript(message.get("voice"), peer.chat_id)
            if text is None:
                return
        if not text.strip():
            return
        if len(text) > 256:
            finish_as(Outcome.INVALID)
            self.api.send(
                peer.chat_id,
                "La petición es demasiado larga. Envíamela en una frase más corta.",
            )
            return
        if text in {"/start", "/help"} or normalize(text) in {
            "ayuda",
            "que puedes hacer",
        }:
            with phase(Phase.RESPONSE, capability="help"):
                self.api.send(peer.chat_id, HELP)
            return
        reply = self.handle(text)
        output = (
            "Esa acción no está disponible en Telegram. Escribe «ayuda» para ver qué puedes hacer aquí."
            if reply.status == "denied"
            else "".join(run.text for run in markdown_runs(reply.text)).strip()
        )
        if reply.status == "confirm":
            output += "\n\nResponde «sí» para confirmar o «cancela»."
        with phase(Phase.DELIVERY):
            for part in chunks(output):
                self.api.send(peer.chat_id, part)

    def _transcript(self, voice: object, chat: int) -> str | None:
        if not isinstance(voice, dict):
            finish_as(Outcome.INVALID)
            self.api.send(chat, "Puedes enviarme texto o una nota de voz.")
            return None
        duration, file_id, size = (
            voice.get("duration"),
            voice.get("file_id"),
            voice.get("file_size"),
        )
        if (
            type(duration) is not int
            or not 1 <= duration <= MAX_VOICE_SECONDS
            or not isinstance(file_id, str)
            or not 1 <= len(file_id) <= 256
            or (
                size is not None
                and (type(size) is not int or not 1 <= size <= MAX_VOICE_BYTES)
            )
        ):
            finish_as(Outcome.INVALID)
            self.api.send(chat, "Envíame una nota de voz de hasta treinta segundos.")
            return None
        try:
            with phase(Phase.CAPTURE):
                audio = self.api.voice(file_id)
                if not audio.startswith(b"OggS"):
                    raise VoiceError("Unexpected voice format")
            transcribe = (
                self.transcribe_approval
                if self.transcribe_approval is not None
                and self.expects_confirmation is not None
                and self.expects_confirmation()
                else self.transcribe
            )
            with phase(Phase.TRANSCRIPTION) as recognition:
                text = transcribe(audio)
                if not text.strip():
                    recognition.outcome = Outcome.NO_SPEECH
        except (VoiceError, TelegramError):
            finish_as(Outcome.ERROR)
            self.api.send(
                chat,
                "No he podido transcribir esa nota. Puedes repetirla o escribir la petición.",
            )
            return None
        if not text.strip():
            finish_as(Outcome.NO_SPEECH)
            self.api.send(chat, "No he detectado voz en la nota.")
            return None
        return text

    def run(self) -> None:
        while True:
            try:
                for update in self.api.updates(self.state.offset):
                    try:
                        self.process(update)
                    except TelegramError:
                        LOG.warning("No se pudo responder a una actualización.")
            except TelegramError:
                LOG.warning("Telegram no disponible. Reintentando.")
                sleep(5)


class NoDesktop:
    def open_app(self, app: str) -> None:
        raise VoiceError(
            "Las acciones de Windows requieren la aplicación de escritorio."
        )

    def change_volume(self, direction: str) -> bool:
        raise VoiceError(
            "Las acciones de Windows requieren la aplicación de escritorio."
        )

    def set_mute(self, muted: bool) -> None:
        raise VoiceError(
            "Las acciones de Windows requieren la aplicación de escritorio."
        )


def start() -> None:
    credentials = Path(os.environ["CREDENTIALS_DIRECTORY"])
    api = Telegram((credentials / "bot-token").read_text(encoding="ascii").strip())
    token = (credentials / "mole-api-token").read_text(encoding="ascii").strip()
    state = State(Path(os.environ["STATE_DIRECTORY"]))
    model = Path(os.environ["MOLE_TELEGRAM_MODEL"])
    session = CommandSession(
        CommandEngine(
            NoDesktop(),
            allowed=ALLOWED,
            notes=FastApiNotes(token),
            calendar=FastApiCalendar(token),
            research=FastApiResearch(token),
            classifier=FastApiClassifier(token),
        )
    )
    client = service_client("mole-telegram", CLIENT_SPANS)
    sink = (
        LangfuseSink(import_module("langfuse"), client) if client is not None else None
    )
    recorder = (
        Recorder(kind="telegram", model=model.name, langfuse=sink) if sink else None
    )
    bot = Bot(
        api,
        state,
        session.handle,
        recognizer(model, max_seconds=32),
        transcribe_approval=recognizer(model.with_name("base"), max_seconds=32),
        expects_confirmation=session.expects_confirmation,
        recorder=recorder,
    )
    try:
        bot.run()
    finally:
        if sink is not None:
            sink.flush()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        start()
    except (OSError, KeyError, TypeError, ValueError, VoiceError, TelegramError):
        raise SystemExit(
            "No se pudo iniciar el bot. Revisa las credenciales y los modelos."
        ) from None
