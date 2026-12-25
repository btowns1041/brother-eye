"""Check finished flights and save an alert for each suspicious stretch.

Run from the project root:  python -m detector.run

It uses the rules and the Isolation Forest, training the model first if there
is no saved one. It reads what a real ground station would have: positions, the
message log and commands. It must never read attack_labels,
the simulator's answer key; tests/test_detector.py checks this.
"""

from psycopg.types.json import Jsonb

from db.connection import connect
from detector.check import check_all
from detector.data import Command, FlightData, Message, Telemetry
from detector.model import MODEL_FILE, Model, load, save
from detector.train import train_default

SUGGESTED_ACTIONS = {
    "gps_spoofing": "Treat this drone's GPS as unreliable for the window. Confirm its "
    "position another way before trusting it.",
    "jamming": "Move this drone to its backup radio link, and check whether other drones "
    "nearby lost contact too.",
    "command_attack": "Confirm these commands with the pilot. If nobody sent them, block "
    "their source and change the link's keys.",
}


def flights_to_check(conn):
    """Finished flights that have no alerts yet, with their drone's top speed."""
    return conn.execute(
        "SELECT f.id, d.max_speed_mps FROM flights f"
        " JOIN drones d ON d.id = f.drone_id"
        " WHERE f.status = 'completed'"
        " AND NOT EXISTS (SELECT 1 FROM alerts a WHERE a.flight_id = f.id)"
        " ORDER BY f.id"
    ).fetchall()


def read_flight(conn, flight_id, max_speed_mps) -> FlightData:
    """Everything the detector may know about one flight."""

    def rows(query):
        return conn.execute(query, (flight_id,)).fetchall()

    return FlightData(
        max_speed_mps=max_speed_mps,
        reports=[
            Telemetry(*row)
            for row in rows(
                "SELECT recorded_at, latitude, longitude, speed_mps, heading_deg"
                " FROM positions WHERE flight_id = %s ORDER BY recorded_at"
            )
        ],
        messages=[
            Message(*row)
            for row in rows(
                "SELECT sequence_number, sent_at, received_at FROM telemetry_messages"
                " WHERE flight_id = %s ORDER BY sequence_number"
            )
        ],
        commands=[
            Command(*row)
            for row in rows(
                "SELECT issued_at, command_type, source FROM commands"
                " WHERE flight_id = %s ORDER BY issued_at, id"
            )
        ],
    )


def is_simulated(conn, flight_id) -> bool:
    row = conn.execute(
        "SELECT source FROM positions WHERE flight_id = %s LIMIT 1", (flight_id,)
    ).fetchone()
    return row is not None and row[0] == "simulator"


def save_alert(conn, flight_id, finding):
    """Save one alert, and record in the audit log that the system raised it."""
    alert_id = conn.execute(
        "INSERT INTO alerts (flight_id, alert_type, score, reason, suggested_action,"
        " window_start, window_end, raised_by)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (
            flight_id,
            finding.alert_type,
            finding.score,
            finding.reason,
            SUGGESTED_ACTIONS[finding.alert_type],
            finding.window_start,
            finding.window_end,
            finding.raised_by,
        ),
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO audit_log (user_id, action, alert_id, details)"
        " VALUES (NULL, 'alert.raised', %s, %s)",
        (alert_id, Jsonb({"score": finding.score, "raised_by": finding.raised_by})),
    )


def detect(conn, model: Model | None = None):
    """Check every flight that needs it. Return (flights checked, alerts raised).

    Without a model, only the rules are used.
    """
    flights = flights_to_check(conn)
    raised = 0
    for flight_id, max_speed_mps in flights:
        # The model learned how simulated drones fly. An airliner looks strange
        # to it even when nothing is wrong, so real aircraft get the rules only.
        usable = model if is_simulated(conn, flight_id) else None
        for finding in check_all(read_flight(conn, flight_id, max_speed_mps), usable):
            save_alert(conn, flight_id, finding)
            raised += 1
    return len(flights), raised


def load_or_train() -> Model:
    if MODEL_FILE.exists():
        return load()
    print("No saved model yet, so training one. This takes a few seconds.")
    model = train_default()
    save(model)
    return model


def main():
    model = load_or_train()
    with connect() as conn:
        checked, raised = detect(conn, model)
    print(f"Checked {checked} flights, raised {raised} alerts.")


if __name__ == "__main__":
    main()
