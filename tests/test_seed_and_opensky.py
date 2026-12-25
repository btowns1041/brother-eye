from datetime import UTC, datetime
from random import Random

from db.seed import add_users, seed
from detector.rules import check_flight
from detector.train import train_default
from simulator.flight import FLIGHT_SECONDS
from simulator.opensky import JUMP_METERS, MAX_SPEED_MPS, spoof, to_points

START = datetime(2026, 1, 1, tzinfo=UTC)
# Made up, in OpenSky's shape: time, latitude, longitude, altitude, speed, track.
ROUTE = [[1000 + 10 * i, 50.0, 8.0 + 0.0315 * i, 9000, 225.0, 90.0] for i in range(35)]


def test_seed_shows_every_attack_type_and_runs_once(db):
    flights, alerts = seed(db, train_default())
    assert flights == 20
    kinds = {row[0] for row in db.execute("SELECT DISTINCT alert_type FROM alerts")}
    assert kinds == {"gps_spoofing", "jamming", "command_attack"}
    assert {row[0] for row in db.execute("SELECT raised_by FROM alerts")} == {"rules", "model"}
    assert alerts >= 9
    # A drone cannot be in two places at once.
    overlaps = db.execute(
        "SELECT count(*) FROM flights a JOIN flights b ON a.drone_id = b.drone_id"
        " AND a.id < b.id AND a.started_at <= b.ended_at AND b.started_at <= a.ended_at"
    ).fetchone()
    assert overlaps == (0,)
    assert seed(db, None) is None


def test_demo_users_are_added_once(db):
    add_users(db, "some-password")
    add_users(db, "some-password")
    rows = db.execute("SELECT username, role FROM users ORDER BY username").fetchall()
    assert rows == [("operator", "operator"), ("viewer", "viewer")]


def test_real_route_becomes_one_report_a_second():
    points = to_points(ROUTE, Random(1), START)
    assert len(points) == FLIGHT_SECONDS
    assert all(90 == p.heading_deg and p.speed_mps == 225 for p in points)
    assert check_flight(points, MAX_SPEED_MPS) == []


def test_route_that_is_short_or_has_a_hole_is_skipped():
    assert to_points(ROUTE[:20], Random(1), START) is None
    assert to_points(ROUTE[:5] + ROUTE[12:], Random(1), START) is None


def test_heading_turns_the_short_way_through_north():
    route = [[*r[:5], 350.0 if i % 2 == 0 else 10.0] for i, r in enumerate(ROUTE)]
    headings = [p.heading_deg for p in to_points(route, Random(1), START)]
    assert all(h >= 349 or h <= 11 for h in headings)


def test_faked_jump_on_a_real_route_is_caught():
    for number in range(20):
        rng = Random(number)
        points = spoof(rng, to_points(ROUTE, rng, START), jump_meters=JUMP_METERS)
        assert check_flight(points, MAX_SPEED_MPS)
