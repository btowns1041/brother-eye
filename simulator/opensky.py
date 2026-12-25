"""Real aircraft routes from the OpenSky Network, to test on real movement.

These are real aircraft, not drones. The attacks added on top are simulated.

Run from the project root:
    python -m simulator.opensky record      watch live traffic for 5 minutes
    python -m simulator.opensky load        save the recording as flights

The recording stays in data/, which git ignores: OpenSky's data is free for
research, but it is not ours to hand out. After one recording, no network is
needed. Aircraft identities are dropped when recording.
"""

import argparse
import json
import math
import ssl
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from random import Random

import certifi

from simulator.flight import FLIGHT_SECONDS, Attack, Point, move, spoof
from simulator.scenario import SimFlight

CACHE = Path(__file__).resolve().parent.parent / "data" / "opensky.json"
# Around Frankfurt airport: busy, and small enough to be a light request.
AREA = {"lamin": 49.3, "lomin": 7.2, "lamax": 50.9, "lomax": 10.0}
URL = "https://opensky-network.org/api/states/all?" + "&".join(f"{k}={v}" for k, v in AREA.items())
POLL_SECONDS = 10  # OpenSky updates no faster than this without an account
MAX_SPEED_MPS = 320
# An airliner covers 250 m each second, so a jump has to be bigger to stand out.
JUMP_METERS = (2000, 5000)


def record(minutes: float) -> None:
    """Ask OpenSky for positions every 10 seconds and save each aircraft's route."""
    routes: dict[str, dict[int, list]] = {}
    # Python from python.org on a Mac has no list of trusted certificates.
    trusted = ssl.create_default_context(cafile=certifi.where())
    polls = int(minutes * 60 / POLL_SECONDS) + 1
    for number in range(polls):
        began = time.monotonic()
        try:
            with urllib.request.urlopen(URL, timeout=20, context=trusted) as response:
                states = json.load(response)["states"] or []
        except (urllib.error.URLError, TimeoutError, ValueError) as error:
            print(f"Request {number + 1} failed, carrying on: {error}")
            states = []
        for state in states:
            when, lon, lat, altitude, on_ground, speed, track = (
                state[3], state[5], state[6], state[7], state[8], state[9], state[10],
            )
            if on_ground or None in (when, lon, lat, altitude, speed, track):
                continue
            routes.setdefault(state[0], {})[when] = [when, lat, lon, altitude, speed, track]
        print(f"{number + 1}/{polls}: {len(routes)} aircraft so far", flush=True)
        if number + 1 < polls:
            time.sleep(max(0, POLL_SECONDS - (time.monotonic() - began)))
    if not routes:
        raise SystemExit("OpenSky sent no aircraft, so nothing was saved.")
    # Keep the movement and drop who it was.
    kept = [[r[t] for t in sorted(r)] for r in routes.values()]
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps(kept), encoding="utf-8")
    print(f"Saved {len(kept)} routes to data/{CACHE.name}.")


def to_points(route: list[list], rng: Random, started_at: datetime) -> list[Point] | None:
    """Fill a route in to one report a second. None if it is too short or has holes.

    OpenSky gives a position about every 10 seconds, so the seconds between are
    a straight line, plus the same 1 m of GPS noise the simulator adds.
    """
    if len(route) < 2 or route[-1][0] - route[0][0] < FLIGHT_SECONDS - 1:
        return None
    if max(b[0] - a[0] for a, b in zip(route, route[1:])) > 30:
        return None
    points = []
    index = 0
    for second in range(FLIGHT_SECONDS):
        when = route[0][0] + second
        while route[index + 1][0] < when:
            index += 1
        a, b = route[index], route[index + 1]
        part = (when - a[0]) / (b[0] - a[0])
        turn = (b[5] - a[5] + 540) % 360 - 180  # the short way round
        latitude, longitude = move(
            a[1] + (b[1] - a[1]) * part,
            a[2] + (b[2] - a[2]) * part,
            rng.gauss(0, 1),
            rng.uniform(0, 360),
        )
        recorded_at = started_at + timedelta(seconds=second)
        points.append(
            Point(
                recorded_at=recorded_at,
                received_at=recorded_at + timedelta(milliseconds=rng.uniform(50, 200)),
                latitude=latitude,
                longitude=longitude,
                altitude_m=round(a[3] + (b[3] - a[3]) * part, 1),
                speed_mps=a[4] + (b[4] - a[4]) * part,
                heading_deg=math.fmod(a[5] + turn * part + 360, 360),
                sequence=second,
            )
        )
    return points


def real_flights(count: int, attacks: int, seed: int, started_at: datetime) -> list[SimFlight]:
    """Flights from the recording. The first few get a faked jump added."""
    if not CACHE.exists():
        raise SystemExit("No recording yet. Run:  python -m simulator.opensky record")
    rng = Random(seed)
    routes = json.loads(CACHE.read_text(encoding="utf-8"))
    rng.shuffle(routes)
    flights = []
    for route in routes:
        if len(flights) == count:
            break
        points = to_points(route, rng, started_at)
        if points is None:
            continue
        labels = []
        if len(flights) < attacks:
            points = spoof(rng, points, jump_meters=JUMP_METERS)
            faked = [p.recorded_at for p in points if p.spoofed]
            labels = [Attack("gps_spoofing", "jump", faked[0], faked[-1])]
        flights.append(SimFlight(points, [], labels))
    return flights


def load(count: int, attacks: int, seed: int) -> None:
    from db.connection import connect
    from simulator.run import save_flight

    started_at = datetime.now(UTC) - timedelta(seconds=FLIGHT_SECONDS)
    flights = real_flights(count, attacks, seed, started_at)
    with connect() as conn:
        for number, flight in enumerate(flights, 1):
            callsign = f"REAL-{number:02d}"
            conn.execute(
                "INSERT INTO drones (callsign, model, max_speed_mps) VALUES (%s, %s, %s)"
                " ON CONFLICT (callsign) DO NOTHING",
                (callsign, "Real aircraft (OpenSky)", MAX_SPEED_MPS),
            )
            drone_id = conn.execute(
                "SELECT id FROM drones WHERE callsign = %s", (callsign,)
            ).fetchone()[0]
            save_flight(conn, drone_id, flight, source="opensky")
    print(f"Saved {len(flights)} real aircraft routes, {min(attacks, len(flights))} attacked.")


def main():
    parser = argparse.ArgumentParser(description="Use real aircraft routes.")
    parser.add_argument("step", choices=["record", "load"])
    parser.add_argument("--minutes", type=float, default=6)
    parser.add_argument("--flights", type=int, default=8)
    parser.add_argument("--attacks", type=int, default=2)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    if args.step == "record":
        record(args.minutes)
    else:
        load(args.flights, args.attacks, args.seed)


if __name__ == "__main__":
    main()
