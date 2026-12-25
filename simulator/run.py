"""Simulate flights and save them to the database.

Run from the project root:
    python -m simulator.run --flights 12 --attacks 2 --drifts 2 --jams 2 --command-attacks 2

--attacks fakes a sudden jump in position and --drifts pulls it away slowly.
--jams disrupts the radio link. --command-attacks sends hostile commands.
--combined hits a flight with a jump and jamming at once. Each flight gets at
most one of these. --together starts every attack at the same moment, as when
one jammer reaches several drones.
"""

import argparse
from datetime import UTC, datetime, timedelta
from random import Random

from db.connection import connect
from simulator.flight import FLIGHT_SECONDS
from simulator.scenario import SimFlight, make_flight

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


def save_flight(conn, drone_id, flight: SimFlight, source="simulator"):
    """Save one finished flight: positions, messages, commands and the answer key."""
    points = flight.points
    flight_id = conn.execute(
        "INSERT INTO flights (drone_id, started_at, ended_at, status)"
        " VALUES (%s, %s, %s, 'completed') RETURNING id",
        (drone_id, points[0].recorded_at, points[-1].recorded_at),
    ).fetchone()[0]

    with conn.cursor() as cursor:
        # Sent as one batch, which is much faster than a round trip per report.
        cursor.executemany(
            "INSERT INTO positions (flight_id, recorded_at, received_at, latitude,"
            " longitude, altitude_m, speed_mps, heading_deg, source)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            [
                (flight_id, p.recorded_at, p.received_at, p.latitude, p.longitude,
                 p.altitude_m, p.speed_mps, p.heading_deg, source)
                for p in points
            ],
            returning=True,
        )
        position_ids = [result.fetchone()[0] for result in cursor.results()]
        labels = [(i, p.technique) for i, p in zip(position_ids, points) if p.spoofed]
        if labels:
            cursor.executemany(
                "INSERT INTO attack_labels (position_id, attack_type, technique)"
                " VALUES (%s, 'gps_spoofing', %s)",
                labels,
            )
        cursor.executemany(
            "INSERT INTO telemetry_messages (flight_id, sequence_number, sent_at, received_at)"
            " VALUES (%s, %s, %s, %s)",
            [(flight_id, p.sequence, p.recorded_at, p.received_at) for p in points],
        )
        if flight.commands:
            cursor.executemany(
                "INSERT INTO commands (flight_id, command_type, source, issued_at)"
                " VALUES (%s, %s, %s, %s)",
                [(flight_id, c.command_type, c.source, c.issued_at) for c in flight.commands],
            )
        if flight.attacks:
            cursor.executemany(
                "INSERT INTO attack_windows (flight_id, attack_type, technique,"
                " started_at, ended_at) VALUES (%s, %s, %s, %s, %s)",
                [
                    (flight_id, a.attack_type, a.technique, a.started_at, a.ended_at)
                    for a in flight.attacks
                ],
            )
    return flight_id


def plan_attacks(rng, flights, attacks, drifts, jams, command_attacks, combined):
    """Choose which flights to attack and how. Return {flight number: techniques}."""
    chosen = (
        [("jump",)] * attacks
        + [("drift",)] * drifts
        # Take turns, so each run shows both kinds.
        + [(("blackout", "degraded")[i % 2],) for i in range(jams)]
        + [(("unauthorized", "odd_sequence")[i % 2],) for i in range(command_attacks)]
        + [("jump", "degraded")] * combined
    )
    return dict(zip(rng.sample(range(flights), len(chosen)), chosen))


def simulate(
    conn,
    flights,
    attacks,
    seed,
    drifts=0,
    jams=0,
    command_attacks=0,
    combined=0,
    together=False,
    minutes_ago=0,
):
    """Save some flights, with attacks on a few of them.

    They end now, or minutes_ago earlier. Keep two runs at least five minutes
    apart, or the same drone would be flying in two places at once.
    """
    rng = Random(seed)
    started_at = datetime.now(UTC) - timedelta(
        minutes=minutes_ago, seconds=FLIGHT_SECONDS
    )
    plan = plan_attacks(rng, flights, attacks, drifts, jams, command_attacks, combined)
    start = 100 if together else None

    for number in range(flights):
        flight = make_flight(rng, started_at, plan.get(number, ()), start)
        drone_id = get_drone(conn, f"SIM-{number + 1:02d}")
        save_flight(conn, drone_id, flight)


def main():
    parser = argparse.ArgumentParser(description="Simulate drone flights.")
    parser.add_argument("--flights", type=int, default=10)
    parser.add_argument("--attacks", type=int, default=3)
    parser.add_argument("--drifts", type=int, default=0)
    parser.add_argument("--jams", type=int, default=0)
    parser.add_argument("--command-attacks", type=int, default=0)
    parser.add_argument("--combined", type=int, default=0)
    parser.add_argument("--together", action="store_true")
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    counts = [args.attacks, args.drifts, args.jams, args.command_attacks, args.combined]
    if min(counts) < 0 or sum(counts) > args.flights:
        parser.error("the attack counts must add up to between 0 and --flights")

    with connect() as conn:
        simulate(
            conn,
            args.flights,
            args.attacks,
            args.seed,
            args.drifts,
            args.jams,
            args.command_attacks,
            args.combined,
            args.together,
        )
    print(f"Saved {args.flights} flights, {sum(counts)} of them attacked.")


if __name__ == "__main__":
    main()
