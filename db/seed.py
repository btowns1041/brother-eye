"""Fill an empty database with a demo: tables, users, flights and alerts.

Run from the project root:  python -m db.seed

Safe to run again: it stops if there are already flights, so it never mixes
demo data into real work. Demo users are added only if DEMO_PASSWORD is set.
"""

import os

from backend.security import hash_password
from db.connection import connect
from db.create_tables import SCHEMA_FILE
from detector.run import detect, load_or_train
from simulator.run import simulate

DEMO_USERS = [("operator", "Demo Operator", "operator"), ("viewer", "Demo Viewer", "viewer")]


def seed(conn, model) -> tuple[int, int] | None:
    """Return (flights, alerts), or None if there was already data."""
    if conn.execute("SELECT EXISTS (SELECT 1 FROM flights)").fetchone()[0]:
        return None
    # Two waves an hour apart, because they use the same drones. In the first,
    # one jammer reaches several drones at the same moment, so the incident page
    # has nearby drones that were hit too.
    simulate(conn, flights=8, attacks=1, seed=11, jams=3, together=True, minutes_ago=60)
    simulate(conn, flights=12, attacks=2, seed=12, drifts=2, command_attacks=2, combined=1)
    return detect(conn, model)


def add_users(conn, password: str) -> None:
    for username, name, role in DEMO_USERS:
        conn.execute(
            "INSERT INTO users (username, display_name, password_hash, role)"
            " VALUES (%s, %s, %s, %s) ON CONFLICT (username) DO NOTHING",
            (username, name, hash_password(password), role),
        )


def main():
    model = load_or_train()
    with connect() as conn:
        conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
        result = seed(conn, model)
        password = os.getenv("DEMO_PASSWORD")
        if password:
            add_users(conn, password)
    if result is None:
        print("There are flights already, so no demo data was added.")
    else:
        print(f"Added {result[0]} demo flights, which raised {result[1]} alerts.")


if __name__ == "__main__":
    main()
