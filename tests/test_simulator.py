import math
from datetime import datetime, timezone
from random import Random

from simulator.flight import FLIGHT_SECONDS, METERS_PER_DEGREE, fly, spoof
from simulator.run import DRONE_MAX_SPEED_MPS, simulate

START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def distance_m(a, b):
    north = (b.latitude - a.latitude) * METERS_PER_DEGREE
    east = (b.longitude - a.longitude) * METERS_PER_DEGREE
    return math.hypot(north, east * math.cos(math.radians(a.latitude)))


def test_same_seed_gives_the_same_flight():
    assert fly(Random(7), START) == fly(Random(7), START)
    assert fly(Random(7), START) != fly(Random(8), START)


def test_normal_flights_never_look_impossible():
    for seed in range(50):
        points = fly(Random(seed), START)
        # Reports are one second apart, so meters moved equals meters per second.
        fastest = max(distance_m(a, b) for a, b in zip(points, points[1:]))
        assert fastest < DRONE_MAX_SPEED_MPS * 1.5
        assert not any(point.spoofed for point in points)


def test_spoofing_moves_only_the_labelled_points():
    for seed in range(50):
        rng = Random(seed)
        real = fly(rng, START)
        faked = spoof(rng, real)
        moved = [distance_m(a, b) for a, b in zip(real, faked)]

        assert 30 <= sum(point.spoofed for point in faked) <= 60
        for point, distance in zip(faked, moved):
            assert distance > 290 if point.spoofed else distance == 0


def test_simulate_saves_flights_and_labels(db):
    simulate(db, flights=4, attacks=2, seed=1)

    positions = db.execute("SELECT count(*) FROM positions").fetchone()[0]
    attacked_flights = db.execute(
        "SELECT count(DISTINCT flight_id) FROM attack_labels"
        " JOIN positions ON positions.id = attack_labels.position_id"
    ).fetchone()[0]
    assert positions == 4 * FLIGHT_SECONDS
    assert attacked_flights == 2


def test_running_twice_reuses_the_drones(db):
    simulate(db, flights=2, attacks=0, seed=1)
    simulate(db, flights=2, attacks=0, seed=2)
    assert db.execute("SELECT count(*) FROM drones").fetchone()[0] == 2
    assert db.execute("SELECT count(*) FROM flights").fetchone()[0] == 4
