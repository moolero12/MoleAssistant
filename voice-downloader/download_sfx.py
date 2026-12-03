"""Generate M.O.L.E.'s short interface cues with ElevenLabs."""

import argparse
import io
import json
import os
import sys
import wave
from array import array
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from download import (
    AUDIO_ROOT,
    MAX_RESPONSE_BYTES,
    OUTPUT_FORMAT,
    REJECTED_REQUESTS,
    SAMPLE_RATE,
    APIError,
    DownloadError,
    ElevenLabs,
    atomic_write,
    exclusive_output,
    read_cost,
    wav_duration,
)

MODEL = "eleven_text_to_sound_v3"
DURATION = 1.0
STANDARD_COST = 40
MAXIMUM_PER_CUE = 200
CUES = {
    "listen_start": (
        "Inicio de escucha",
        "Two soft ascending notes, a short low note then a higher note.",
    ),
    "listen_end": (
        "Fin de captura",
        "Two soft descending notes, a short high note then a lower note.",
    ),
    "confirmed": (
        "Confirmación",
        "Three quick bright ascending notes with a clean resolved final note.",
    ),
    "error": (
        "Error",
        "Two low hollow electronic pulses, with a clear gap and a subdued rough edge.",
    ),
    "cancelled": (
        "Cancelación",
        "Two very quick and quiet dry soft clicks, the second lower and softer.",
    ),
    "mic_muted": (
        "Micrófono silenciado",
        "One low soft rounded electronic click, like gently closing a switch.",
    ),
    "mic_unmuted": (
        "Micrófono restaurado",
        "One bright soft high tick with a brief upward pitch bend.",
    ),
    "standby": (
        "Vuelta a la espera",
        "One warm low electronic tone with a short downward glide and gentle fade.",
    ),
}
BASE_PROMPT = (
    "Minimal electronic interface earcon for a quiet desktop voice assistant. "
    "Clean mono sine-like timbre at moderate level. Start immediately and finish cleanly. "
    "No speech, vocals, music, background, or long reverb. "
)


def load_manifest(output):
    try:
        manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {
            "schema_version": 1,
            "provider": "ElevenLabs",
            "model": MODEL,
            "format": OUTPUT_FORMAT,
            "use": "non-commercial",
            "attribution": "elevenlabs.io",
            "sounds": {},
            "pending": None,
        }
    if (
        not isinstance(manifest, dict)
        or manifest.get("schema_version") != 1
        or manifest.get("model") != MODEL
        or manifest.get("format") != OUTPUT_FORMAT
        or not isinstance(manifest.get("sounds"), dict)
        or "pending" not in manifest
    ):
        raise DownloadError("El manifiesto de señales tiene un formato inválido.")
    return manifest


def save_manifest(output, manifest):
    data = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    atomic_write(output / "manifest.json", data.encode("utf-8"))


def check_wav(output, cue, entry):
    if not isinstance(entry, dict) or entry.get("path") != f"{cue}.wav":
        return False
    try:
        with (output / entry["path"]).open("rb") as handle:
            data = handle.read(MAX_RESPONSE_BYTES + 1)
        return (
            len(data) <= MAX_RESPONSE_BYTES
            and sha256(data).hexdigest() == entry.get("sha256")
            and wav_duration(data) == entry.get("duration_seconds")
        )
    except (OSError, DownloadError):
        return False


def normalize_wav(data):
    with wave.open(io.BytesIO(data), "rb") as source:
        rate = source.getframerate()
        width = source.getsampwidth()
        channels = source.getnchannels()
        frames = source.getnframes()
        raw = source.readframes(frames)
    if (
        channels not in (1, 2)
        or width not in (1, 2, 3, 4)
        or not 8_000 <= rate <= 96_000
    ):
        raise DownloadError(
            f"PCM de señal no compatible: {channels} canales, {width * 8} bits, {rate} Hz."
        )
    if not frames or len(raw) != frames * width * channels:
        raise DownloadError("El WAV original está vacío o truncado.")
    if (channels, width, rate) == (1, 2, SAMPLE_RATE):
        return data

    # SFX may be stereo even when the requested rate matches the mono voice bank.
    if width == 2:
        samples = array("h", raw)
        if sys.byteorder != "little":
            samples.byteswap()
    elif width == 1:
        samples = array("h", ((sample - 128) << 8 for sample in raw))
    else:
        samples = array(
            "h",
            (
                int.from_bytes(raw[i : i + width], "little", signed=True)
                >> (8 * (width - 2))
                for i in range(0, len(raw), width)
            ),
        )
    if channels == 2:
        samples = array(
            "h",
            ((left + right) // 2 for left, right in zip(samples[::2], samples[1::2])),
        )
    if rate != SAMPLE_RATE:
        span = rate / SAMPLE_RATE
        resampled = array("h")
        for frame in range(max(1, round(frames / span))):
            position = min(frame * span, frames - 1)
            if span > 1:
                # Average the contributing input samples when reducing the sample rate.
                end = min(frames, max(int(position) + 1, round(position + span)))
                section = samples[int(position) : end]
                resampled.append(round(sum(section) / len(section)))
            else:
                lower = int(position)
                higher = min(lower + 1, frames - 1)
                resampled.append(
                    round(
                        samples[lower]
                        + (samples[higher] - samples[lower]) * (position - lower)
                    )
                )
        samples = resampled
    if sys.byteorder != "little":
        samples.byteswap()

    result = io.BytesIO()
    with wave.open(result, "wb") as target:
        target.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
        target.writeframes(samples.tobytes())
    return result.getvalue()


def publish_cue(output, manifest):
    pending = manifest["pending"]
    cue = pending["id"]
    incoming = output / f".{cue}.received.wav"
    with incoming.open("rb") as handle:
        data = handle.read(MAX_RESPONSE_BYTES + 1)
    if len(data) > MAX_RESPONSE_BYTES or sha256(data).hexdigest() != pending.get(
        "raw_sha256"
    ):
        raise DownloadError(
            f"El WAV original de {cue} no coincide con la respuesta registrada."
        )
    try:
        data = normalize_wav(data)
    except (wave.Error, EOFError) as error:
        raise DownloadError(
            f"ElevenLabs no devolvió un WAV PCM utilizable para {cue}."
        ) from error
    duration = wav_duration(data)
    if not 0.25 <= duration <= 1.5:
        raise DownloadError(
            f"ElevenLabs devolvió una duración inesperada para {cue}: {duration} s."
        )
    label, description = CUES[cue]
    entry = {
        "id": cue,
        "label": label,
        "path": f"{cue}.wav",
        "prompt": BASE_PROMPT + description,
        "duration_seconds": duration,
        "sha256": sha256(data).hexdigest(),
        "request_id": pending.get("request_id"),
        "character_cost": pending.get("character_cost"),
        "requested_at": pending["requested_at"],
        "subscription_tier": pending["subscription_tier"],
        "subscription_status": pending["subscription_status"],
    }
    pending["receipt"] = entry
    save_manifest(output, manifest)
    atomic_write(output / entry["path"], data)
    manifest["sounds"][cue] = entry
    manifest["pending"] = None
    save_manifest(output, manifest)
    incoming.unlink(missing_ok=True)
    return entry


def recover_saved_cue(output, manifest):
    pending = manifest["pending"]
    if pending is None:
        return
    cue = pending.get("id") if isinstance(pending, dict) else None
    if cue not in CUES:
        raise DownloadError("El manifiesto tiene una señal pendiente inválida.")
    entry = pending.get("receipt")
    if check_wav(output, cue, entry):
        manifest["sounds"][cue] = entry
        manifest["pending"] = None
        save_manifest(output, manifest)
        (output / f".{cue}.received.wav").unlink(missing_ok=True)
        return
    if (output / f".{cue}.received.wav").is_file():
        publish_cue(output, manifest)
        return
    reference = f" ({pending['request_id']})" if pending.get("request_id") else ""
    raise DownloadError(
        f"Resultado incierto para {cue}{reference}. Comprueba el historial de ElevenLabs."
    )


def download_cue(api, output, manifest, cue, tier, status):
    label, description = CUES[cue]
    request = {
        "text": BASE_PROMPT + description,
        "model_id": MODEL,
        "duration_seconds": DURATION,
        "loop": False,
    }
    started_at = datetime.now(UTC).isoformat(timespec="seconds")
    # Journal each POST before sending it so a failed run cannot silently repeat a charge.
    manifest["pending"] = {"id": cue, "requested_at": started_at}
    save_manifest(output, manifest)
    endpoint = f"/v1/sound-generation?output_format={OUTPUT_FORMAT}"
    try:
        data, request_id, raw_cost = api.request(
            "POST", endpoint, json.dumps(request).encode("utf-8")
        )
    except APIError as error:
        if error.status in REJECTED_REQUESTS:
            manifest["pending"] = None
        elif error.request_id:
            manifest["pending"]["request_id"] = error.request_id
        save_manifest(output, manifest)
        raise

    cost = read_cost(raw_cost)
    manifest["pending"].update(
        {
            "request_id": request_id,
            "character_cost": cost,
            "raw_sha256": sha256(data).hexdigest(),
            "subscription_tier": tier,
            "subscription_status": status,
        }
    )
    save_manifest(output, manifest)
    # Keep the received audio until the normalized copy and its receipt are both on disk.
    atomic_write(output / f".{cue}.received.wav", data)
    entry = publish_cue(output, manifest)
    print(
        f"Guardado: {label} ({entry['duration_seconds']:.2f} s, {cost} créditos).",
        flush=True,
    )
    if cost is None or cost > MAXIMUM_PER_CUE:
        raise DownloadError(
            "La señal se ha guardado. Comprueba el coste antes de continuar."
        )


def execute(output):
    with exclusive_output(output):
        manifest = load_manifest(output)
        recover_saved_cue(output, manifest)
        pending = [
            cue
            for cue in CUES
            if not check_wav(output, cue, manifest["sounds"].get(cue))
        ]
        if not pending:
            print("Las ocho señales ya están disponibles.")
            return
        key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
        if (
            not key.isascii()
            or not key
            or any(not 33 <= ord(char) <= 126 for char in key)
        ):
            raise DownloadError("Configura una clave válida en ELEVENLABS_API_KEY.")

        api = ElevenLabs(key)
        account = api.get_json("/v1/user/subscription")
        if not isinstance(account, dict):
            raise DownloadError("ElevenLabs no devolvió los datos de suscripción.")
        tier = str(account.get("tier", "unknown")).strip().lower()
        status = str(account.get("status", "unknown")).strip().lower()
        limit, used = account.get("character_limit"), account.get("character_count")
        if type(limit) is not int or type(used) is not int or min(limit, used) < 0:
            raise DownloadError("No se pudo verificar el saldo de ElevenLabs.")
        allowance = max(0, limit - used)
        pay_as_you_go = tier == "payg" and status == "active"
        # A PAYG balance kicks in after the included allowance, so reserve the upper estimate.
        if status == "free_disabled" or not (
            tier == "free" or status == "free" or pay_as_you_go
        ):
            raise DownloadError(
                f"Se esperaba una cuenta Free o PAYG. "
                f"ElevenLabs indica plan {tier!r} y estado {status!r}."
            )
        planned_cost = len(pending) * (
            MAXIMUM_PER_CUE if pay_as_you_go else STANDARD_COST
        )
        if planned_cost > allowance:
            raise DownloadError(
                f"Cuota incluida disponible: {allowance}. "
                f"El lote necesita un margen de {planned_cost} créditos en este plan."
            )

        print(
            f"Plan {tier}, estado {status}. Cuota incluida disponible: {allowance}. "
            f"Señales pendientes: {len(pending)}. "
            f"Estimación: {len(pending) * STANDARD_COST} créditos.",
            flush=True,
        )
        for cue in pending:
            download_cue(api, output, manifest, cue, tier, status)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Descarga las ocho señales de interfaz de M.O.L.E."
    )
    action = parser.add_mutually_exclusive_group()
    action.add_argument(
        "--execute",
        action="store_true",
        help="Genera las señales con una cuenta Free autorizada.",
    )
    action.add_argument(
        "--validate",
        action="store_true",
        help="Comprueba los WAV sin consultar ElevenLabs.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=AUDIO_ROOT / "sfx",
        help="Directorio del banco de señales.",
    )
    args = parser.parse_args(argv)
    try:
        if args.execute:
            execute(args.output)
        manifest = load_manifest(args.output)
        valid = sum(
            check_wav(args.output, cue, manifest["sounds"].get(cue)) for cue in CUES
        )
        print(f"Señales WAV válidas: {valid}/{len(CUES)}.")
        if manifest["pending"] is not None:
            print("El manifiesto tiene una petición pendiente.")
        if args.execute or args.validate:
            return int(valid != len(CUES) or manifest["pending"] is not None)
        print(
            f"Estimación para las señales pendientes: {(len(CUES) - valid) * STANDARD_COST} créditos."
        )
        return 0
    except (DownloadError, OSError, UnicodeError, json.JSONDecodeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print(
            "\nSeñales interrumpidas. Los WAV completos se conservan.", file=sys.stderr
        )
        return 130


if __name__ == "__main__":
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
