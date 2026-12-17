"""Small client for the fixed Telegram Bot API origin."""

import json
import re
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from .commands.notes import NoRedirect

ORIGIN = "https://api.telegram.org"
MAX_UPDATE_BYTES = 2 * 1024 * 1024
MAX_VOICE_BYTES = 2 * 1024 * 1024
TOKEN = re.compile(r"[0-9]{5,20}:[A-Za-z0-9_-]{20,100}")
FILE_PATH = re.compile(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*")


class TelegramError(Exception):
    """A redacted transport or protocol failure."""


class Telegram:
    def __init__(self, token: str) -> None:
        if not TOKEN.fullmatch(token):
            raise TelegramError("Invalid Telegram bot token")
        self._token = token
        self._http = build_opener(ProxyHandler({}), NoRedirect())

    def _read(self, request: Request, *, bound: int, timeout: int) -> bytes:
        try:
            with self._http.open(request, timeout=timeout) as response:
                body = response.read(bound + 1)
        except HTTPError as error:
            error.close()
            raise TelegramError(f"Telegram HTTP {error.code}") from None
        except (OSError, HTTPException, ValueError):
            raise TelegramError("Telegram is unreachable") from None
        if len(body) > bound:
            raise TelegramError("Telegram response exceeds the limit")
        return body

    def _call(self, method: str, payload: dict, timeout: int = 12) -> object:
        request = Request(
            f"{ORIGIN}/bot{self._token}/{method}",
            data=json.dumps(payload, ensure_ascii=False).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            parsed = json.loads(
                self._read(request, bound=MAX_UPDATE_BYTES, timeout=timeout)
            )
        except (ValueError, RecursionError):
            raise TelegramError("Invalid Telegram response") from None
        if not isinstance(parsed, dict) or parsed.get("ok") is not True:
            raise TelegramError("Telegram rejected the request")
        return parsed.get("result")

    def identity(self) -> str:
        result = self._call("getMe", {})
        if not isinstance(result, dict):
            raise TelegramError("Could not verify the bot")
        name = result.get("username")
        if (
            result.get("is_bot") is not True
            or not isinstance(name, str)
            or not re.fullmatch(r"[A-Za-z0-9_]{5,64}", name)
        ):
            raise TelegramError("Could not verify the bot")
        return name

    def has_webhook(self) -> bool:
        result = self._call("getWebhookInfo", {})
        if not isinstance(result, dict) or not isinstance(result.get("url"), str):
            raise TelegramError("Invalid Telegram webhook status")
        return bool(result["url"])

    def updates(self, offset: int) -> list[dict]:
        result = self._call(
            "getUpdates",
            {
                "offset": offset,
                "timeout": 25,
                "limit": 20,
                "allowed_updates": ["message"],
            },
            timeout=35,
        )
        if not isinstance(result, list):
            raise TelegramError("Invalid update list")
        return [update for update in result if isinstance(update, dict)]

    def send(self, chat: int, text: str) -> None:
        self._call(
            "sendMessage",
            {
                "chat_id": chat,
                "text": text,
                "link_preview_options": {"is_disabled": True},
            },
        )

    def voice(self, file_id: str) -> bytes:
        result = self._call("getFile", {"file_id": file_id})
        path = result.get("file_path") if isinstance(result, dict) else None
        if (
            not isinstance(path, str)
            or not FILE_PATH.fullmatch(path)
            or any(segment in {".", ".."} for segment in path.split("/"))
        ):
            raise TelegramError("Invalid voice file path")
        request = Request(f"{ORIGIN}/file/bot{self._token}/{path}")
        return self._read(request, bound=MAX_VOICE_BYTES, timeout=20)
