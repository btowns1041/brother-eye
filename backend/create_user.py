"""Add an operator or a viewer.

Run from the project root:
    python -m backend.create_user --username sam --name "Sam Lee" --role operator

It asks for the password, so the password never appears in your shell history.
"""

import argparse
import sys
from getpass import getpass

import psycopg

from backend.security import hash_password
from db.connection import connect

MIN_PASSWORD_LENGTH = 8


def ask_for_password() -> str | None:
    """Ask twice without showing it. Return None if it is too short or differs."""
    password = getpass("Password: ")
    if len(password) < MIN_PASSWORD_LENGTH:
        print(f"Use at least {MIN_PASSWORD_LENGTH} characters.")
        return None
    if getpass("Same password again: ") != password:
        print("The passwords did not match.")
        return None
    return password


def main() -> int:
    parser = argparse.ArgumentParser(description="Add a user.")
    parser.add_argument("--username", required=True)
    parser.add_argument("--name", required=True, help="name shown in the app")
    parser.add_argument("--role", required=True, choices=["operator", "viewer"])
    args = parser.parse_args()

    password = ask_for_password()
    if password is None:
        return 1

    try:
        with connect() as conn:
            conn.execute(
                "INSERT INTO users (username, display_name, password_hash, role)"
                " VALUES (%s, %s, %s, %s)",
                (args.username, args.name, hash_password(password), args.role),
            )
    except psycopg.errors.UniqueViolation:
        print(f"The username '{args.username}' is taken.")
        return 1

    print(f"Added {args.role} '{args.username}'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
