import math
from datetime import UTC, datetime
from random import Random

from detector.rules import Report, find_jumps
from simulator.flight import (
    BASE_LATITUDE,
    BASE_LONGITUDE,
    CLIMB_RATE_MPS,
    FLIGHT_SECONDS,
    METERS_PER_DEGREE,
    TURN_RATE_DEG_PER_S,
    drift,
    fly,
    offset_m,
    spoof,
)
from simulator.run import DRONE_MAX_SPEED_MPS, simulate

START = datetime(2026, 1, 1, tzinfo=UTC)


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



def heading_changes(points):
    """How far the reported heading turned each second, -180 to 180 degrees."""
    return [(b.heading_deg - a.heading_deg + 540) % 360 - 180 for a, b in zip(points, points[1:])]


def test_flights_fly_mostly_straight_legs():
    for seed in range(50):
        turns = [abs(turn) for turn in heading_changes(fly(Random(seed), START))]
        # Most seconds are spent on a straight leg, not turning.
        assert sum(turn < 2 for turn in turns) / len(turns) > 0.7
        # And there are some real turns between legs.
        assert max(turns) > 10


def test_turns_and_climbs_are_gentle():
    for seed in range(50):
        points = fly(Random(seed), START)
        # A gust adds about half a degree, so allow a little over the limit.
        assert max(abs(turn) for turn in heading_changes(points)) < TURN_RATE_DEG_PER_S + 3
        climbs = [abs(b.altitude_m - a.altitude_m) for a, b in zip(points, points[1:])]
        assert max(climbs) <= CLIMB_RATE_MPS + 0.1
        assert all(40 <= point.altitude_m <= 130 for point in points)


def test_drones_stay_in_the_area():
    for seed in range(50):
        for point in fly(Random(seed), START):
            north, east = offset_m(BASE_LATITUDE, BASE_LONGITUDE, point.latitude, point.longitude)
            assert math.hypot(north, east) < 5000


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
    # The normal radio link loses about 1 % of reports.
    assert 0.95 * 4 * FLIGHT_SECONDS < positions <= 4 * FLIGHT_SECONDS
    assert attacked_flights == 2


def test_running_twice_reuses_the_drones(db):
    simulate(db, flights=2, attacks=0, seed=1)
    simulate(db, flights=2, attacks=0, seed=2)
    assert db.execute("SELECT count(*) FROM drones").fetchone()[0] == 2
    assert db.execute("SELECT count(*) FROM flights").fetchone()[0] == 4


def test_drift_moves_only_the_labelled_points_and_comes_back():
    for seed in range(50):
        rng = Random(seed)
        real = fly(rng, START)
        faked = drift(rng, real)
        moved = [distance_m(a, b) for a, b in zip(real, faked)]
        labelled = [m for point, m in zip(faked, moved) if point.spoofed]

        assert 90 <= len(labelled) <= 150
        assert all(point.technique == "drift" for point in faked if point.spoofed)
        assert all(m == 0 for point, m in zip(faked, moved) if not point.spoofed)
        # Starts and ends a few metres off, and is pulled well away in between.
        assert labelled[0] < 6 and labelled[-1] < 6
        assert max(labelled) > 100


def test_drift_never_looks_impossibly_fast():
    """The point of a drift: the Phase 1 speed rule cannot see it."""
    for seed in range(50):
        rng = Random(seed)
        faked = drift(rng, fly(rng, START))
        reports = [Report(p.recorded_at, p.latitude, p.longitude) for p in faked]
        assert find_jumps(reports, DRONE_MAX_SPEED_MPS) == []


def test_drift_keeps_the_reported_speed_and_heading():
    rng = Random(3)
    real = fly(rng, START)
    faked = drift(rng, real)
    assert [(p.speed_mps, p.heading_deg) for p in faked] == [
        (p.speed_mps, p.heading_deg) for p in real
    ]


def test_simulate_labels_each_technique(db):
    simulate(db, flights=5, attacks=2, seed=1, drifts=2)
    rows = db.execute(
        "SELECT technique, count(DISTINCT flight_id) FROM attack_labels"
        " JOIN positions ON positions.id = attack_labels.position_id"
        " GROUP BY technique ORDER BY technique"
    ).fetchall()
    assert rows == [("drift", 2), ("jump", 2)]

