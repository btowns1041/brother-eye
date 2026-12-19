"""Change a user's password, and sign them out everywhere.

Run from the project root:  python -m backend.set_password --username sam

It asks for the new password, so it never appears in your shell history.
"""

import argparse
import sys

from psycopg.types.json import Jsonb

from backend.create_user import ask_for_password
from backend.security import hash_password
from db.connection import connect


def set_password(conn, username, password) -> bool:
    """Save the new password. Return False if there is no such user."""
    row = conn.execute(
        "UPDATE users SET password_hash = %s WHERE username = %s RETURNING id",
        (hash_password(password), username),
    ).fetchone()
    if row is None:
        return False
    # End every existing sign-in, so an old one cannot keep using the account.
    conn.execute("DELETE FROM sessions WHERE user_id = %s", (row[0],))
    conn.execute(
        "INSERT INTO audit_log (user_id, action, details)"
        " VALUES (NULL, 'user.password_changed', %s)",
        (Jsonb({"username": username}),),
    )
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Change a user's password.")
    parser.add_argument("--username", required=True)
    args = parser.parse_args()

    password = ask_for_password()
    if password is None:
        return 1

    with connect() as conn:
        if not set_password(conn, args.username, password):
            print(f"No user called '{args.username}'.")
            return 1

    print(f"Changed the password for '{args.username}' and signed them out.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
