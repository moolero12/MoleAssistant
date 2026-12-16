"""Prepare a private local Langfuse stack without overwriting existing credentials."""

import argparse
from pathlib import Path
from secrets import token_hex
from shutil import copyfile

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / ".mole/langfuse-local")
    parser.add_argument("--email", required=True, help="Local sign-in email")
    args = parser.parse_args()
    if (
        not args.email.isascii()
        or not all(char.isalnum() or char in "@._+-" for char in args.email)
        or args.email.count("@") != 1
    ):
        parser.error("Provide a plain email address.")
    folder = args.directory.resolve()
    # Refuse to replace an installed stack or generate new keys for existing data.
    try:
        folder.mkdir(parents=True, mode=0o700)
    except FileExistsError:
        parser.exit(
            1,
            "The destination already exists. Keep its credentials and Compose files.\n",
        )
    settings = {
        key: token_hex(32)
        for key in (
            "POSTGRES_PASSWORD",
            "CLICKHOUSE_PASSWORD",
            "REDIS_AUTH",
            "MINIO_ROOT_PASSWORD",
            "SALT",
            "ENCRYPTION_KEY",
            "NEXTAUTH_SECRET",
            "LANGFUSE_INIT_USER_PASSWORD",
        )
    }
    settings.update(
        LANGFUSE_INIT_USER_EMAIL=args.email,
        LANGFUSE_INIT_PROJECT_PUBLIC_KEY=f"pk-lf-{token_hex(24)}",
        LANGFUSE_INIT_PROJECT_SECRET_KEY=f"sk-lf-{token_hex(24)}",
    )
    with (folder / ".env").open("x", encoding="utf-8") as file:
        file.write("".join(f"{key}={value}\n" for key, value in settings.items()))
    (folder / ".env").chmod(0o600)
    copyfile(ROOT / "deploy/langfuse/compose.yaml", folder / "compose.yaml")
    print(
        f"Langfuse configuration created in {folder}. Sign-in details are in its private .env."
    )


if __name__ == "__main__":
    main()
