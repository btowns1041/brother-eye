"""Check that the app can reach Postgres.

Run from the project root:  python db/check_connection.py
"""

import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def main() -> int:
    # A DATABASE_URL already set in the shell wins over the one in .env.
    load_dotenv(ENV_FILE)
    url = os.getenv("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set. Copy .env.example to .env and fill it in.")
        return 1

    try:
        with psycopg.connect(url, connect_timeout=5) as conn:
            row = conn.execute(
                "SELECT current_user, current_database(), version()"
            ).fetchone()
    except psycopg.Error as error:
        print(f"Connection failed ({type(error).__name__}):\n{error}")
        return 1

    user, database, version = row
    print(f"Connected to {database} as {user}")
    print(version)
    return 0


if __name__ == "__main__":
    sys.exit(main())
