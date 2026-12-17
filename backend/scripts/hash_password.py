"""Generate an Argon2 password hash for ADMIN_PASSWORD_HASH in .env."""

import getpass
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.security import hash_password


def main() -> None:
    """Prompt for a password securely and print its Argon2 hash."""
    password = getpass.getpass("Enter password for ADMIN_EMAIL (min 8 chars): ")
    confirm = getpass.getpass("Confirm password: ")
    if password != confirm:
        print("Error: Passwords do not match.", file=sys.stderr)
        sys.exit(1)
    try:
        hashed = hash_password(password)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    print("\nAdd this line to your .env file:")
    print(f"ADMIN_PASSWORD_HASH={hashed}")


if __name__ == "__main__":
    main()
