"""Set the shared staff password. Run it again to change it and log everyone out."""

import secrets
import sys
from getpass import getpass
from pathlib import Path

from dotenv import set_key

from api.auth import (
    MIN_PASSWORD_LENGTH,
    PASSWORD_HASH_VAR,
    SESSION_SECRET_VAR,
    hash_password,
)

ENV_FILE = Path(__file__).resolve().parent / ".env.local"


def main() -> None:
    password = getpass("New staff password (typing stays hidden): ")
    if len(password) < MIN_PASSWORD_LENGTH:
        sys.exit(f"Use at least {MIN_PASSWORD_LENGTH} characters. Nothing was changed.")
    if password != getpass("Type it again: "):
        sys.exit("The passwords did not match. Nothing was changed.")

    set_key(ENV_FILE, PASSWORD_HASH_VAR, hash_password(password))
    set_key(ENV_FILE, SESSION_SECRET_VAR, secrets.token_urlsafe(32))
    print("Staff password saved. Restart the API to use it.")


if __name__ == "__main__":
    main()
