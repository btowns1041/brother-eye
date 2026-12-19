"""Check finished flights and save an alert for each suspicious stretch.

Run from the project root:  python -m detector.run

It reads drones, flights and positions only. It must never read attack_labels,
the simulator's answer key; tests/test_detector.py checks this.
"""

from psycopg.types.json import Jsonb

from db.connection import connect
from detector.rules import Report, check_flight

SUGGESTED_ACTION = (
    "Treat this drone's GPS as unreliable for the window. Confirm its position "
    "another way before trusting it."
)


def flights_to_check(conn):
    """Finished flights that have no alerts yet, with their drone's top speed."""
    return conn.execute(
        "SELECT f.id, d.max_speed_mps FROM flights f"
        " JOIN drones d ON d.id = f.drone_id"
        " WHERE f.status = 'completed'"
        " AND NOT EXISTS (SELECT 1 FROM alerts a WHERE a.flight_id = f.id)"
        " ORDER BY f.id"
    ).fetchall()


def read_reports(conn, flight_id):
    rows = conn.execute(
        "SELECT recorded_at, latitude, longitude FROM positions"
        " WHERE flight_id = %s ORDER BY recorded_at",
        (flight_id,),
    ).fetchall()
    return [Report(*row) for row in rows]


def save_alert(conn, flight_id, finding):
    """Save one alert, and record in the audit log that the system raised it."""
    alert_id = conn.execute(
        "INSERT INTO alerts (flight_id, alert_type, score, reason, suggested_action,"
        " window_start, window_end)"
        " VALUES (%s, 'gps_spoofing', %s, %s, %s, %s, %s) RETURNING id",
        (
            flight_id,
            finding.score,
            finding.reason,
            SUGGESTED_ACTION,
            finding.window_start,
            finding.window_end,
        ),
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO audit_log (user_id, action, alert_id, details)"
        " VALUES (NULL, 'alert.raised', %s, %s)",
        (alert_id, Jsonb({"score": finding.score})),
    )


def detect(conn):
    """Check every flight that needs it. Return (flights checked, alerts raised)."""
    flights = flights_to_check(conn)
    raised = 0
    for flight_id, max_speed_mps in flights:
        for finding in check_flight(read_reports(conn, flight_id), max_speed_mps):
            save_alert(conn, flight_id, finding)
            raised += 1
    return len(flights), raised


def main():
    with connect() as conn:
        checked, raised = detect(conn)
    print(f"Checked {checked} flights, raised {raised} alerts.")


if __name__ == "__main__":
    main()
