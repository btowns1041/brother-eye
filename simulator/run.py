"""Simulate flights and save them to the database.

Run from the project root:  python -m simulator.run --flights 10 --attacks 3 --drifts 2

--attacks fakes a sudden jump in position; --drifts pulls it away slowly.
Each attacked flight gets one or the other.
"""

import argparse
from datetime import datetime, timedelta, timezone
from random import Random

from db.connection import connect
from simulator.flight import FLIGHT_SECONDS, drift, fly, spoof

DRONE_MAX_SPEED_MPS = 20


def get_drone(conn, callsign):
    """Return the drone's ID, adding the drone if it is new."""
    conn.execute(
        "INSERT INTO drones (callsign, model, max_speed_mps) VALUES (%s, %s, %s)"
        " ON CONFLICT (callsign) DO NOTHING",
        (callsign, "Simulated quadcopter", DRONE_MAX_SPEED_MPS),
    )
    row = conn.execute("SELECT id FROM drones WHERE callsign = %s", (callsign,)).fetchone()
    return row[0]


def save_flight(conn, drone_id, points):
    """Save one finished flight, its positions and its attack labels."""
    flight_id = conn.execute(
        "INSERT INTO flights (drone_id, started_at, ended_at, status)"
        " VALUES (%s, %s, %s, 'completed') RETURNING id",
        (drone_id, points[0].recorded_at, points[-1].recorded_at),
    ).fetchone()[0]

    for point in points:
        position_id = conn.execute(
            "INSERT INTO positions (flight_id, recorded_at, received_at, latitude,"
            " longitude, altitude_m, speed_mps, heading_deg, source)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'simulator') RETURNING id",
            (
                flight_id,
                point.recorded_at,
                point.received_at,
                point.latitude,
                point.longitude,
                point.altitude_m,
                point.speed_mps,
                point.heading_deg,
            ),
        ).fetchone()[0]
        if point.spoofed:
            conn.execute(
                "INSERT INTO attack_labels (position_id, attack_type, technique)"
                " VALUES (%s, 'gps_spoofing', %s)",
                (position_id, point.technique),
            )


def simulate(conn, flights, attacks, seed, drifts=0):
    """Save some flights and fake the GPS on a few of them.

    attacks flights get a sudden jump and drifts flights a slow drift. A flight
    gets at most one attack.
    """
    rng = Random(seed)
    started_at = datetime.now(timezone.utc) - timedelta(seconds=FLIGHT_SECONDS)
    attacked = set(rng.sample(range(flights), attacks))
    drifted = set()
    if drifts:  # only draw when needed, so older seeds give the same flights
        drifted = set(rng.sample(sorted(set(range(flights)) - attacked), drifts))

    for number in range(flights):
        points = fly(rng, started_at)
        if number in attacked:
            points = spoof(rng, points)
        elif number in drifted:
            points = drift(rng, points)
        drone_id = get_drone(conn, f"SIM-{number + 1:02d}")
        save_flight(conn, drone_id, points)


def main():
    parser = argparse.ArgumentParser(description="Simulate drone flights.")
    parser.add_argument("--flights", type=int, default=10)
    parser.add_argument("--attacks", type=int, default=3)
    parser.add_argument("--drifts", type=int, default=0)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    if args.attacks < 0 or args.drifts < 0 or args.attacks + args.drifts > args.flights:
        parser.error("--attacks plus --drifts must be between 0 and --flights")

    with connect() as conn:
        simulate(conn, args.flights, args.attacks, args.seed, args.drifts)
    print(
        f"Saved {args.flights} flights: {args.attacks} with a jump attack, "
        f"{args.drifts} with a drift attack."
    )


if __name__ == "__main__":
    main()
