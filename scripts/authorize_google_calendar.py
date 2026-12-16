"""Authorize a Google desktop OAuth client and save the Calendar refresh token."""

import argparse
import base64
import hashlib
import hmac
import json
import os
import secrets
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from time import monotonic
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

SCOPE = "https://www.googleapis.com/auth/calendar.events.owned"
AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"


class NoRedirect(HTTPRedirectHandler):
    max_redirections = 0


def authorize(client: dict[str, str]) -> str:
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    code: str | None = None
    finished = False

    class Callback(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            nonlocal code, finished
            url = urlsplit(self.path)
            query = parse_qs(url.query)
            received = query.get("state", [""])[0]
            is_valid = url.path == "/oauth2callback" and hmac.compare_digest(
                received.encode("utf-8"), state.encode("ascii")
            )
            if is_valid:
                code = query.get("code", [""])[0] or None
                finished = True
            self.send_response(200 if code else 400)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            message = (
                "Autorización recibida. Vuelve a M.O.L.E."
                if code
                else "No se ha autorizado Google Calendar."
            )
            self.wfile.write(message.encode("utf-8"))

        def log_message(self, format: str, *args: object) -> None:
            # Callback URLs contain the authorization code.
            return

    with HTTPServer(("127.0.0.1", 0), Callback) as server:
        server.timeout = 1
        redirect = f"http://127.0.0.1:{server.server_port}/oauth2callback"
        url = (
            AUTHORIZE
            + "?"
            + urlencode(
                {
                    "client_id": client["client_id"],
                    "redirect_uri": redirect,
                    "response_type": "code",
                    "scope": SCOPE,
                    "access_type": "offline",
                    "prompt": "consent",
                    "state": state,
                    "code_challenge": challenge.decode("ascii").rstrip("="),
                    "code_challenge_method": "S256",
                }
            )
        )
        print("Autoriza Google Calendar en el navegador abierto.")
        if not webbrowser.open(url):
            print(url)
        deadline = monotonic() + 180
        while not finished and monotonic() < deadline:
            server.handle_request()
    if not code:
        raise ValueError("Google Calendar authorization was not completed")
    data = urlencode(
        {
            **client,
            "code": code,
            "code_verifier": verifier,
            "grant_type": "authorization_code",
            "redirect_uri": redirect,
        }
    )
    request = Request(TOKEN_URL, data=data.encode(), method="POST")
    with build_opener(ProxyHandler({}), NoRedirect()).open(
        request, timeout=15
    ) as result:
        response = json.load(result)
    token = response.get("refresh_token")
    if not isinstance(token, str) or not token:
        raise ValueError("Google did not return a refresh token")
    return token


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Autoriza Google Calendar para M.O.L.E."
    )
    parser.add_argument("--client", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        print("El archivo de destino ya existe. Usa otro nombre.", file=sys.stderr)
        return 1
    try:
        desktop = json.loads(args.client.read_text(encoding="utf-8-sig"))["installed"]
        client = {key: desktop[key] for key in ("client_id", "client_secret")}
        token = authorize(client)
        output = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(output, "w", encoding="utf-8") as file:
            json.dump({**client, "refresh_token": token}, file)
    except (OSError, ValueError, KeyError, TypeError):
        print(
            "No se pudo completar la autorización de Google Calendar.", file=sys.stderr
        )
        return 1
    print("Autorización guardada en el archivo indicado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
