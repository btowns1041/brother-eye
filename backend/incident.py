"""Everything the incident page shows about one alert.

That is the alert, its flight and drone, the flight's track, and the other
drones that were close by while it happened. Whether a nearby drone was also
hit comes from its own alerts, never from the simulator's labels: this page is
part of what the operator sees, so it must not look at the answer key.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

import psycopg
from psycopg import sql

from detector.rules import Report, distance_m
from ontology.loader import Ontology

NEARBY_RADIUS_M = 1000
# Positions are faked during the alert window, so also look this far before
# and after it, when the drone reported where it really was. The replay on the
# incident page covers the same stretch.
WINDOW_PADDING = timedelta(seconds=60)


@dataclass(frozen=True)
class Nearby:
    """Another flight that came within the radius, and its closest moment."""

    flight_id: int
    closest_m: float
    closest_at: datetime


def find_nearby(
    own: list[Report], others: dict[int, list[Report]], radius_m: float = NEARBY_RADIUS_M
) -> list[Nearby]:
    """Flights that came within radius_m of own, closest first.

    Two reports are compared only if they were recorded in the same second,
    because a drone that passed the same spot a minute later was never close.
    """
    own_by_second = {report.recorded_at.replace(microsecond=0): report for report in own}
    found = []
    for flight_id, reports in others.items():
        closest = None
        for report in reports:
            mine = own_by_second.get(report.recorded_at.replace(microsecond=0))
            if mine is None:
                continue
            meters = distance_m(mine, report)
            if closest is None or meters < closest.closest_m:
                closest = Nearby(flight_id, meters, report.recorded_at)
        if closest is not None and closest.closest_m <= radius_m:
            found.append(closest)
    return sorted(found, key=lambda item: item.closest_m)


def fetch_object(conn: psycopg.Connection, ontology: Ontology, type_name: str, key) -> dict | None:
    """One object by primary key, with only the properties the ontology lists."""
    object_type = ontology.active_objects[type_name]
    columns = list(object_type.properties)
    query = sql.SQL("SELECT {columns} FROM {table} WHERE {key} = %s").format(
        columns=sql.SQL(", ").join(map(sql.Identifier, columns)),
        table=sql.Identifier(object_type.table),
        key=sql.Identifier(object_type.primary_key),
    )
    row = conn.execute(query, (key,)).fetchone()
    return None if row is None else dict(zip(columns, row))


def load_incident(conn: psycopg.Connection, ontology: Ontology, alert_id: int) -> dict | None:
    """The data for one incident page, or None if there is no such alert."""
    alert = fetch_object(conn, ontology, "Alert", alert_id)
    if alert is None:
        return None
    flight = fetch_object(conn, ontology, "Flight", alert["flight_id"])
    drone = fetch_object(conn, ontology, "Drone", flight["drone_id"])
    start = alert["window_start"] - WINDOW_PADDING
    end = alert["window_end"] + WINDOW_PADDING

    track = [
        {
            "recorded_at": row[0],
            "latitude": row[1],
            "longitude": row[2],
            "altitude_m": row[3],
            # From the flight controller, not GPS, so the page uses it to turn
            # the drone model. It stays true while the position is faked.
            "heading_deg": row[4],
            "in_window": alert["window_start"] <= row[0] <= alert["window_end"],
        }
        for row in conn.execute(
            "SELECT recorded_at, latitude, longitude, altitude_m, heading_deg FROM positions"
            " WHERE flight_id = %s ORDER BY recorded_at",
            (flight["id"],),
        )
    ]
    own = [
        Report(point["recorded_at"], point["latitude"], point["longitude"])
        for point in track
        if start <= point["recorded_at"] <= end
    ]

    # Every other flight's positions during the same stretch of time.
    others: dict[int, list[dict]] = {}
    for row in conn.execute(
        "SELECT flight_id, recorded_at, latitude, longitude, altitude_m, heading_deg"
        " FROM positions"
        " WHERE flight_id <> %s AND recorded_at BETWEEN %s AND %s"
        " ORDER BY flight_id, recorded_at",
        (flight["id"], start, end),
    ):
        others.setdefault(row[0], []).append(
            {
                "recorded_at": row[1],
                "latitude": row[2],
                "longitude": row[3],
                "altitude_m": row[4],
                "heading_deg": row[5],
            }
        )
    reports = {
        flight_id: [Report(p["recorded_at"], p["latitude"], p["longitude"]) for p in points]
        for flight_id, points in others.items()
    }

    nearby = []
    for item in find_nearby(own, reports):
        other_drone = conn.execute(
            "SELECT d.id, d.callsign FROM flights f JOIN drones d ON d.id = f.drone_id"
            " WHERE f.id = %s",
            (item.flight_id,),
        ).fetchone()
        # The nearby drone's own alerts whose windows overlap this stretch.
        alert_ids = [
            row[0]
            for row in conn.execute(
                "SELECT id FROM alerts WHERE flight_id = %s"
                " AND window_start <= %s AND window_end >= %s ORDER BY window_start",
                (item.flight_id, end, start),
            )
        ]
        nearby.append(
            {
                "flight_id": item.flight_id,
                "drone": {"id": other_drone[0], "callsign": other_drone[1]},
                "closest_m": round(item.closest_m, 1),
                "closest_at": item.closest_at,
                "alert_ids": alert_ids,
                "track": others[item.flight_id],
            }
        )

    return {
        "alert": alert,
        "flight": flight,
        "drone": drone,
        "replay": {"start": start, "end": end},
        "track": track,
        "nearby": nearby,
    }
