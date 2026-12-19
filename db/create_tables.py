"""Create any table in schema.sql that does not exist yet.

Run from the project root:  python -m db.create_tables
"""

from pathlib import Path

from db.connection import connect

SCHEMA_FILE = Path(__file__).resolve().parent / "schema.sql"


def main():
    # Leaving the "with" block commits. An error undoes everything.
    with connect() as conn:
        conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
    print("Tables are up to date.")


if __name__ == "__main__":
    main()
