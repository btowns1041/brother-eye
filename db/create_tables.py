"""Create every table in schema.sql.

Run from the project root:  python -m db.create_tables
"""

import sys
from pathlib import Path

import psycopg

from db.connection import connect

SCHEMA_FILE = Path(__file__).resolve().parent / "schema.sql"


def main() -> int:
    try:
        # Leaving the "with" block commits. An error undoes everything.
        with connect() as conn:
            conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
    except psycopg.errors.DuplicateTable as error:
        print(f"Nothing changed, the tables already exist: {error}")
        return 1

    print("Tables created.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
