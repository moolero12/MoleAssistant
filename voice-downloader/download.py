"""Generate M.O.L.E. voice clips with ElevenLabs."""

import argparse
import http.client
import io
import json
import math
import os
import re
import sys
import tempfile
import unicodedata
import wave
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any, TypedDict, cast

ROOT = Path(__file__).resolve().parent
AUDIO_ROOT = ROOT.parent / "assets" / "audio"
LANGUAGE = "es-ES"
PACKS = ("essential", "extended", "future")
PREVIEW_ID = "startup.ready"
MODEL = "eleven_v4"
OUTPUT_FORMAT = "wav_24000"
API_HOST = "api.elevenlabs.io"
SAMPLE_RATE = 24_000
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
REQUEST_TIMEOUT = 45
SLUG = re.compile(r"[a-z][a-z0-9_]{0,39}")
VOICE_ID = re.compile(r"[A-Za-z0-9]{1,64}")
REQUEST_ID = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
WINDOWS_RESERVED = {
    "con",
    "prn",
    "aux",
    "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}
REJECTED_REQUESTS = {400, 401, 403, 404, 422, 429}


class DownloadError(Exception):
    """A failure that can be shown without exposing request credentials."""


class APIError(DownloadError):
    def __init__(self, status, request_id):
        self.status = status
        self.request_id = request_id
        message = {
            400: "revisa la solicitud y el formato de audio",
            401: "revisa ELEVENLABS_API_KEY",
            403: "revisa los permisos de la clave y el plan",
            404: "revisa la voz y su acceso desde esta cuenta",
            422: "la API rechazó los parámetros enviados",
            429: "se ha alcanzado un límite de la API",
        }.get(status, "respuesta inesperada de ElevenLabs")
        reference = f" [request-id: {request_id}]" if request_id else ""
        super().__init__(f"ElevenLabs HTTP {status}: {message}.{reference}")


@dataclass(frozen=True)
class Clip:
    id: str
    category: str
    pack: str
    text: str
    register: str = "neutral"

    @classmethod
    def from_json(cls, entry):
        try:
            clip = cls(**entry)
        except TypeError as error:
            raise DownloadError(
                "Hay una entrada de catálogo con campos inválidos."
            ) from error
        if not all(isinstance(value, str) for value in asdict(clip).values()):
            raise DownloadError("Los campos de cada frase deben ser texto.")
        parts = clip.id.split(".")
        if (
            len(parts) < 2
            or not all(SLUG.fullmatch(part) for part in parts)
            or parts[0] in WINDOWS_RESERVED
            or not SLUG.fullmatch(clip.category)
            or clip.category in WINDOWS_RESERVED
        ):
            raise DownloadError(f"ID o categoría no válidos: {clip.id!r}.")
        if clip.pack not in PACKS or clip.register not in {"neutral", "sir"}:
            raise DownloadError(f"Lote o tratamiento no válidos: {clip.id}.")
        normalized = unicodedata.normalize("NFC", clip.text.strip())
        if not 1 <= len(normalized) <= 500 or any(
            ord(char) < 32 for char in normalized
        ):
            raise DownloadError(
                f"El texto de {clip.id} debe tener entre 1 y 500 caracteres en una línea."
            )
        return cls(clip.id, clip.category, clip.pack, normalized, clip.register)

    @property
    def path(self) -> str:
        return f"{LANGUAGE}/{self.category}/{self.id}.wav"

    def fingerprint(self, voice_id: str) -> str:
        source = json.dumps(
            [self.text, voice_id, MODEL, OUTPUT_FORMAT], ensure_ascii=False
        )
        return sha256(source.encode("utf-8")).hexdigest()


def load_catalog(path: Path) -> dict[str, Clip]:
    catalog = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(catalog, dict) or catalog.get("language") != LANGUAGE:
        raise DownloadError(f"El idioma del catálogo debe ser {LANGUAGE}.")
    if not isinstance(catalog.get("clips"), list):
        raise DownloadError("El catálogo debe contener una lista de frases.")
    clips = {}
    for entry in catalog["clips"]:
        clip = Clip.from_json(entry)
        if clip.id in clips:
            raise DownloadError(f"ID repetido en el catálogo: {clip.id}.")
        clips[clip.id] = clip
    if PREVIEW_ID not in clips or clips[PREVIEW_ID].pack != "essential":
        raise DownloadError(f"El lote esencial debe incluir la muestra {PREVIEW_ID}.")
    return clips


def validate_voice_id(value):
    if not isinstance(value, str) or not VOICE_ID.fullmatch(value):
        raise DownloadError("Indica un ID válido en ELEVENLABS_VOICE_ID.")
    return value


def wav_duration(content: bytes) -> float:
    try:
        with wave.open(io.BytesIO(content), "rb") as wav:
            if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) != (
                SAMPLE_RATE,
                1,
                2,
            ):
                raise DownloadError(
                    "El audio debe ser WAV PCM de 16 bits, mono, a 24 kHz."
                )
            frames = wav.getnframes()
            if frames == 0 or len(wav.readframes(frames)) != 2 * frames:
                raise DownloadError("El WAV está vacío o incompleto.")
    except (wave.Error, EOFError) as error:
        raise DownloadError("La respuesta no contiene un WAV válido.") from error
    return round(frames / SAMPLE_RATE, 6)


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
            temp_path = Path(temporary.name)
            temporary.write(data)
            temporary.flush()
            os.fsync(temporary.fileno())
        temp_path.replace(path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


@contextmanager
def exclusive_output(root):
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".download.lock").open("a+b") as lock:
        # The OS releases the lock even if the downloader exits unexpectedly.
        try:
            if sys.platform == "win32":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise DownloadError(
                "No se pudo bloquear la salida. Comprueba si hay otra descarga en curso."
            ) from error
        yield


class BankState(TypedDict):
    schema_version: int
    language: str
    clips: dict[str, Any]
    pending: dict[str, Any] | None
    approved_preview: dict[str, str] | None


class Bank:
    def __init__(self, root):
        self.root = root.resolve()
        self.manifest_path = self.root / "manifest.json"
        self.state: BankState = {
            "schema_version": 1,
            "language": LANGUAGE,
            "clips": {},
            "pending": None,
            "approved_preview": None,
        }
        try:
            state = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        if (
            not isinstance(state, dict)
            or state.get("schema_version") != 1
            or state.get("language") != LANGUAGE
            or not isinstance(state.get("clips"), dict)
            or (
                state.get("pending") is not None
                and not isinstance(state["pending"], dict)
            )
        ):
            raise DownloadError("El manifiesto no tiene un formato válido.")
        # A provider-specific run must not modify a bank generated by another engine.
        if "voice" in state:
            raise DownloadError(
                "Este banco usa otro motor. Indica un directorio separado con --output."
            )
        self.state.update(cast(BankState, state))

    def save(self):
        data = json.dumps(self.state, ensure_ascii=False, indent=2) + "\n"
        atomic_write(self.manifest_path, data.encode("utf-8"))

    def clip_file(self, clip):
        path = self.root / clip.path
        if not path.resolve().is_relative_to(self.root):
            raise DownloadError(f"La ruta de {clip.id} queda fuera del banco de voz.")
        return path

    def matches(self, clip, entry):
        if not isinstance(entry, dict) or entry.get("path") != clip.path:
            return False
        try:
            path = self.clip_file(clip)
            with path.open("rb") as handle:
                content = handle.read(MAX_RESPONSE_BYTES + 1)
            return (
                len(content) <= MAX_RESPONSE_BYTES
                and sha256(content).hexdigest() == entry.get("sha256")
                and wav_duration(content) == entry.get("duration_seconds")
            )
        except (OSError, DownloadError):
            return False

    def current(self, clip, voice_id=None):
        entry = self.state["clips"].get(clip.id)
        if not isinstance(entry, dict):
            return False
        recorded_voice = entry.get("voice_id")
        return (
            isinstance(recorded_voice, str)
            and (voice_id is None or recorded_voice == voice_id)
            and entry.get("id") == clip.id
            and entry.get("text") == clip.text
            and entry.get("model") == MODEL
            and entry.get("format") == OUTPUT_FORMAT
            and entry.get("fingerprint") == clip.fingerprint(recorded_voice)
            and self.matches(clip, entry)
        )

    def pending_clip(self):
        pending = self.state["pending"]
        if pending is None:
            raise DownloadError("No hay ninguna petición pendiente.")
        return Clip.from_json(pending.get("clip"))

    def pending_message(self):
        pending = self.state["pending"]
        if pending is None:
            return ""
        clip = self.pending_clip()
        request_id = pending.get("request_id")
        reference = f" (request-id: {request_id})" if request_id else ""
        return (
            f"Petición pendiente: {clip.id}{reference}. "
            "Comprueba el historial de ElevenLabs antes de intentar otra descarga."
        )

    def begin(self, clip, voice_id):
        # Persist intent before the POST so a crash cannot cause an automatic second charge.
        self.state["pending"] = {
            "clip": asdict(clip),
            "voice_id": voice_id,
            "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        self.save()

    def discard_pending(self):
        self.state["pending"] = None
        self.save()

    def commit(self, clip, entry):
        self.state["clips"][clip.id] = entry
        self.discard_pending()

    def save_wav(self, clip, content, character_cost, request_id):
        pending = self.state["pending"]
        if pending is None:
            raise DownloadError("No hay ninguna petición pendiente.")
        voice_id = validate_voice_id(pending.get("voice_id"))
        entry = {
            **asdict(clip),
            "path": clip.path,
            "voice_id": voice_id,
            "model": MODEL,
            "format": OUTPUT_FORMAT,
            "fingerprint": clip.fingerprint(voice_id),
            "duration_seconds": wav_duration(content),
            "sha256": sha256(content).hexdigest(),
            "character_cost": character_cost,
            "request_id": request_id,
            "requested_at": pending["started_at"],
        }
        # The receipt lets a later run adopt a complete WAV if publishing the manifest fails.
        pending["receipt"] = entry
        self.save()
        atomic_write(self.clip_file(clip), content)
        self.commit(clip, entry)

    def recover_completed_write(self):
        if self.state["pending"] is None:
            return
        clip = self.pending_clip()
        receipt = self.state["pending"].get("receipt")
        if self.matches(clip, receipt):
            self.commit(clip, receipt)
            print(f"Recuperado del intento anterior: {clip.id}.")


class ElevenLabs:
    def __init__(self, api_key):
        self.api_key = api_key

    def request(self, method, path, body=None):
        headers = {"xi-api-key": self.api_key}
        if body is not None:
            headers["Content-Type"] = "application/json"
        connection = http.client.HTTPSConnection(API_HOST, timeout=REQUEST_TIMEOUT)
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            response_id = response.getheader("request-id", "")
            request_id = response_id if REQUEST_ID.fullmatch(response_id) else None
            if response.status != 200:
                raise APIError(response.status, request_id)
            content = response.read(MAX_RESPONSE_BYTES + 1)
            if len(content) > MAX_RESPONSE_BYTES:
                raise DownloadError(
                    "La respuesta de ElevenLabs supera el tamaño permitido."
                )
            return content, request_id, response.getheader("character-cost")
        except (OSError, http.client.HTTPException) as error:
            raise DownloadError(
                "Se ha interrumpido la conexión con ElevenLabs."
            ) from error
        finally:
            connection.close()

    def get_json(self, path):
        content, _, _ = self.request("GET", path)
        try:
            return json.loads(content)
        except (UnicodeError, json.JSONDecodeError) as error:
            raise DownloadError(
                "ElevenLabs devolvió una respuesta de cuenta inválida."
            ) from error

    def check_account(self, voice_id):
        voice = self.get_json(f"/v1/voices/{voice_id}")
        if not isinstance(voice, dict) or voice.get("voice_id") != voice_id:
            raise DownloadError(
                "ElevenLabs no ha confirmado el acceso a la voz seleccionada."
            )
        sharing = voice.get("sharing")
        if isinstance(sharing, dict) and sharing.get("rate"):
            raise DownloadError(
                "La voz tiene una tarifa personalizada que este programa no puede estimar."
            )

        models = self.get_json("/v1/models")
        if not isinstance(models, list):
            raise DownloadError("ElevenLabs no ha devuelto la lista de modelos.")
        model = next(
            (
                item
                for item in models
                if isinstance(item, dict) and item.get("model_id") == MODEL
            ),
            None,
        )
        if model is None or model.get("can_do_text_to_speech") is not True:
            raise DownloadError(
                "Eleven v4 no está disponible para síntesis con esta cuenta."
            )
        rates = model.get("model_rates")
        rate = (
            rates.get("character_cost_multiplier", 1) if isinstance(rates, dict) else 1
        )
        if type(rate) not in (int, float) or not math.isfinite(rate) or rate <= 0:
            raise DownloadError("No se pudo verificar la tarifa de Eleven v4.")

        subscription = self.get_json("/v1/user/subscription")
        if not isinstance(subscription, dict):
            raise DownloadError("ElevenLabs no ha devuelto la cuota de la cuenta.")
        limit = subscription.get("character_limit")
        used = subscription.get("character_count")
        if type(limit) is not int or type(used) is not int or min(limit, used) < 0:
            raise DownloadError("No se pudo verificar la cuota incluida en la cuenta.")
        return max(0, limit - used), max(1, rate)

    def synthesize(self, clip, voice_id):
        body = json.dumps(
            {"text": clip.text, "model_id": MODEL}, ensure_ascii=False
        ).encode("utf-8")
        path = f"/v1/text-to-speech/{voice_id}?output_format={OUTPUT_FORMAT}"
        return self.request("POST", path, body)


def read_cost(raw):
    try:
        cost = float(raw)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(cost) or cost < 0:
        return None
    return int(cost) if cost.is_integer() else cost


def download_clip(api, bank, clip, voice_id):
    bank.begin(clip, voice_id)
    try:
        content, request_id, raw_cost = api.synthesize(clip, voice_id)
        if request_id:
            bank.state["pending"]["request_id"] = request_id
            bank.save()
        cost = read_cost(raw_cost)
        bank.save_wav(clip, content, cost, request_id)
    except APIError as error:
        if error.status in REJECTED_REQUESTS:
            bank.discard_pending()
            raise
        if error.request_id:
            bank.state["pending"]["request_id"] = error.request_id
            bank.save()
        raise DownloadError(f"{error} {bank.pending_message()}") from error
    except (DownloadError, OSError) as error:
        raise DownloadError(f"{error} {bank.pending_message()}") from error
    print(
        f"Guardado: {clip.id} ({cost if cost is not None else 'desconocido'} créditos).",
        flush=True,
    )
    return cost


def confirm(prompt):
    try:
        return input(prompt).strip().casefold() in {"sí", "si"}
    except EOFError:
        return False


def review_preview(bank, preview):
    preview_entry = bank.state["clips"][preview.id]
    approval = {key: preview_entry[key] for key in ("fingerprint", "sha256")}
    if bank.state["approved_preview"] == approval:
        return True
    print(f"Escucha la muestra: {bank.clip_file(preview)}")
    if not confirm(
        "Si la voz y la pronunciación son correctas, escribe «sí» para aceptar la muestra: "
    ):
        return False
    bank.state["approved_preview"] = approval
    bank.save()
    return True


def generate(bank, selected, preview, voice_id, max_credits):
    bank.recover_completed_write()
    if bank.state["pending"] is not None:
        raise DownloadError(bank.pending_message())
    pending = show_plan(bank, selected, voice_id)
    preview_exists = bank.current(preview, voice_id)
    if not pending:
        if preview in selected:
            return 0 if review_preview(bank, preview) else 1
        return 0
    if not preview_exists and preview not in pending:
        raise DownloadError(f"Genera primero la muestra: --clip {PREVIEW_ID}.")
    if sum(len(clip.text) for clip in pending) > max_credits:
        raise DownloadError("Las frases pendientes superan --max-credits.")
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if (
        not api_key
        or not api_key.isascii()
        or any(ord(char) < 33 or ord(char) > 126 for char in api_key)
    ):
        raise DownloadError("Indica una clave válida en ELEVENLABS_API_KEY.")

    api = ElevenLabs(api_key)
    available, rate = api.check_account(voice_id)
    estimated = [math.ceil(len(clip.text) * rate) for clip in pending]
    required = sum(estimated)
    print(
        f"Estimación para esta cuenta: {required} créditos. Cuota disponible: {available}."
    )
    if required > max_credits or required > available:
        raise DownloadError("El lote supera el límite aprobado o la cuota incluida.")

    if preview_exists and not review_preview(bank, preview):
        print("Muestra pendiente de aprobación. Descarga detenida.")
        return 1
    prompt = f"Escribe «sí» para autorizar {len(pending)} peticiones y hasta {required} créditos: "
    if not confirm(prompt):
        print("Descarga cancelada.")
        return 0

    for clip, expected_cost in zip(pending, estimated, strict=True):
        cost = download_clip(api, bank, clip, voice_id)
        if cost is None or cost > expected_cost:
            raise DownloadError(
                "El WAV está guardado. Comprueba el coste registrado en ElevenLabs "
                "antes de continuar con el lote."
            )
        if clip == preview and not review_preview(bank, preview):
            print("Muestra pendiente de aprobación. Descarga detenida.")
            return 1
    print(f"Lote completo. Manifiesto: {bank.manifest_path}")
    return 0


def show_plan(bank, selected, voice_id):
    pending = [clip for clip in selected if not bank.current(clip, voice_id)]
    characters = sum(len(clip.text) for clip in pending)
    print(
        f"Frases seleccionadas ({len(selected)}) · disponibles ({len(selected) - len(pending)}) "
        f"· peticiones pendientes ({len(pending)})."
    )
    print(
        f"{characters} caracteres pendientes · {characters} créditos estimados a tarifa estándar de Eleven v4."
    )
    for pack in PACKS:
        count = sum(1 for clip in pending if clip.pack == pack)
        if count:
            print(f"  {pack} · pendientes ({count})")
    if bank.state["pending"] is not None:
        print(bank.pending_message())
    return pending


def validate_bank(bank, selected, voice_id):
    invalid = [clip.id for clip in selected if not bank.current(clip, voice_id)]
    print(f"WAV válidos: {len(selected) - len(invalid)}/{len(selected)}.")
    if invalid:
        print("Pendientes, desactualizados o dañados: " + ", ".join(invalid[:8]))
        if len(invalid) > 8:
            print(f"Y {len(invalid) - 8} más.")
    if bank.state["pending"] is not None:
        print(bank.pending_message())
    return int(bool(invalid or bank.state["pending"]))


def reconcile(bank, recovered_wav):
    bank.recover_completed_write()
    if bank.state["pending"] is None:
        print("No hay peticiones pendientes.")
        return 0
    clip = bank.pending_clip()
    print(bank.pending_message())
    if recovered_wav is None:
        prompt = f"Si has verificado que {clip.id} no se generó ni se cobró, escribe «sí» para habilitar un nuevo intento: "
        if confirm(prompt):
            bank.discard_pending()
            print("Petición pendiente resuelta. Puedes preparar una nueva descarga.")
        return 0

    with recovered_wav.open("rb") as handle:
        content = handle.read(MAX_RESPONSE_BYTES + 1)
    if len(content) > MAX_RESPONSE_BYTES:
        raise DownloadError("El WAV recuperado supera el tamaño permitido.")
    wav_duration(content)
    if confirm(
        f"Si el WAV recuperado corresponde a {clip.id} y a la voz indicada, escribe «sí» para importarlo: "
    ):
        request_id = bank.state["pending"].get("request_id")
        bank.save_wav(clip, content, None, request_id)
        print(f"WAV recuperado: {bank.clip_file(clip)}")
    return 0


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Descarga el catálogo de voz de M.O.L.E. con Eleven v4."
    )
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument(
        "--pack", choices=(*PACKS, "all"), help="Lote de frases (por defecto: all)."
    )
    selection.add_argument("--clip", metavar="ID", help="Selecciona una sola frase.")
    action = parser.add_mutually_exclusive_group()
    action.add_argument(
        "--execute",
        action="store_true",
        help="Habilita la descarga tras confirmar su coste.",
    )
    action.add_argument(
        "--validate",
        action="store_true",
        help="Valida los WAV y el manifiesto sin consultar la API.",
    )
    action.add_argument(
        "--recover-wav",
        type=Path,
        metavar="ARCHIVO",
        help="Importa el WAV de una petición pendiente.",
    )
    action.add_argument(
        "--clear-pending",
        action="store_true",
        help="Resuelve una petición confirmada como no cobrada.",
    )
    parser.add_argument(
        "--max-credits", type=int, help="Máximo de créditos para esta ejecución."
    )
    parser.add_argument(
        "--catalog",
        type=Path,
        default=ROOT / "catalog.es-ES.json",
        help="Catálogo JSON en UTF-8.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=AUDIO_ROOT / "voice",
        help="Directorio del banco de voz.",
    )
    args = parser.parse_args(argv)
    if args.execute and (args.max_credits is None or args.max_credits < 1):
        parser.error("--execute requiere --max-credits mayor que cero.")
    if not args.execute and args.max_credits is not None:
        parser.error("--max-credits requiere --execute.")
    return args


def main(argv=None):
    args = parse_args(argv)
    try:
        if args.recover_wav is not None or args.clear_pending:
            with exclusive_output(args.output):
                return reconcile(Bank(args.output), args.recover_wav)

        clips = load_catalog(args.catalog)
        preview = clips[PREVIEW_ID]
        if args.clip is not None:
            if args.clip not in clips:
                raise DownloadError(f"No hay ninguna frase con el ID {args.clip!r}.")
            selected = [clips[args.clip]]
        else:
            selected = [
                clip for clip in clips.values() if args.pack in (None, "all", clip.pack)
            ]
            if preview in selected:
                selected.remove(preview)
                selected.insert(0, preview)

        if not selected:
            raise DownloadError("El lote seleccionado no contiene frases.")
        voice_id = os.environ.get("ELEVENLABS_VOICE_ID", "").strip() or None
        if voice_id is not None or args.execute:
            voice_id = validate_voice_id(voice_id)

        if args.execute:
            with exclusive_output(args.output):
                return generate(
                    Bank(args.output), selected, preview, voice_id, args.max_credits
                )

        bank = Bank(args.output)
        if args.validate:
            return validate_bank(bank, selected, voice_id)
        show_plan(bank, selected, voice_id)
        return 0
    except (DownloadError, OSError, UnicodeError, json.JSONDecodeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print(
            "\nDescarga interrumpida. Los WAV completados se conservan.",
            file=sys.stderr,
        )
        return 130


if __name__ == "__main__":
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
