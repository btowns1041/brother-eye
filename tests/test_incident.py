import inspect
from datetime import datetime, timedelta, timezone

import pytest

from backend import incident
from backend.incident import find_nearby, load_incident
from detector.rules import Report
from ontology.loader import load_ontology

T0 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
# One degree of latitude is about 111,320 m, so this is about 500 m north.
DEG_500_M = 500 / 111_320


def line(seconds, latitude=40.0, longitude=-100.0, step_deg=0.0, start=T0):
    """A drone heading north, one report per second."""
    return [
        Report(start + timedelta(seconds=s), latitude + s * step_deg, longitude)
        for s in range(seconds)
    ]


# find_nearby, with made-up reports


def test_flight_500_m_away_is_found():
    found = find_nearby(line(10), {2: line(10, latitude=40.0 + DEG_500_M)})
    assert [item.flight_id for item in found] == [2]
    assert found[0].closest_m == pytest.approx(500, abs=5)


def test_flight_2_km_away_is_left_out():
    assert find_nearby(line(10), {2: line(10, latitude=40.0 + 4 * DEG_500_M)}) == []


def test_same_place_at_other_times_is_not_nearby():
    later = line(10, start=T0 + timedelta(minutes=10))
    assert find_nearby(line(10), {2: later}) == []


def test_closest_moment_is_kept():
    # Starts about 900 m north and closes in by about 60 m a second.
    approaching = line(11, latitude=40.0 + 1.8 * DEG_500_M, step_deg=-0.12 * DEG_500_M)
    found = find_nearby(line(11), {2: approaching})
    assert found[0].closest_m == pytest.approx(300, abs=5)
    assert found[0].closest_at == T0 + timedelta(seconds=10)


def test_reports_a_few_milliseconds_apart_still_match():
    offset = line(10, latitude=40.0 + DEG_500_M, start=T0 + timedelta(milliseconds=120))
    assert len(find_nearby(line(10), {2: offset})) == 1


def test_closest_flight_comes_first():
    others = {2: line(10, latitude=40.0 + 1.6 * DEG_500_M), 3: line(10, latitude=40.0 + DEG_500_M)}
    assert [item.flight_id for item in find_nearby(line(10), others)] == [3, 2]


def test_incident_code_never_reads_the_labels():
    assert "attack_labels" not in inspect.getsource(incident)


# load_incident, against flights stored in the test tables


def add_flight(db, callsign, latitude, seconds=120):
    drone_id = db.execute(
        "INSERT INTO drones (callsign, model, max_speed_mps) VALUES (%s, 'Test', 20)"
        " RETURNING id",
        (callsign,),
    ).fetchone()[0]
    flight_id = db.execute(
        "INSERT INTO flights (drone_id, started_at, ended_at, status)"
        " VALUES (%s, %s, %s, 'completed') RETURNING id",
        (drone_id, T0, T0 + timedelta(seconds=seconds)),
    ).fetchone()[0]
    for report in line(seconds, latitude=latitude, step_deg=10 / 111_320):
        db.execute(
            "INSERT INTO positions (flight_id, recorded_at, received_at, latitude, longitude,"
            " altitude_m, speed_mps, heading_deg, source)"
            " VALUES (%s, %s, %s, %s, %s, 80, 10, 0, 'simulator')",
            (flight_id, report.recorded_at, report.recorded_at, report.latitude, report.longitude),
        )
    return flight_id


def add_alert(db, flight_id, start_s, end_s):
    return db.execute(
        "INSERT INTO alerts (flight_id, alert_type, score, reason, suggested_action,"
        " window_start, window_end) VALUES (%s, 'gps_spoofing', 2, 'test', 'Review',"
        " %s, %s) RETURNING id",
        (flight_id, T0 + timedelta(seconds=start_s), T0 + timedelta(seconds=end_s)),
    ).fetchone()[0]


@pytest.fixture
def scene(db):
    """Flight A has the alert. B flies 500 m beside it and has its own alert.
    C flies 3 km away."""
    a = add_flight(db, "ALPHA", 40.0)
    b = add_flight(db, "BRAVO", 40.0 + DEG_500_M)
    add_flight(db, "CHARLIE", 40.0 + 6 * DEG_500_M)
    return {
        "alert": add_alert(db, a, 40, 70),
        "flight": a,
        "nearby_flight": b,
        "nearby_alert": add_alert(db, b, 50, 80),
    }


def test_incident_has_the_alert_and_its_whole_track(db, scene):
    result = load_incident(db, load_ontology(), scene["alert"])
    assert result["alert"]["id"] == scene["alert"]
    assert result["drone"]["callsign"] == "ALPHA"
    assert len(result["track"]) == 120
    # Seconds 40 to 70, both ends included.
    assert sum(point["in_window"] for point in result["track"]) == 31
    # The page turns the drone model by its reported heading.
    assert all(point["heading_deg"] == 0 for point in result["track"])


def test_only_the_close_drone_is_nearby_with_its_own_alert(db, scene):
    nearby = load_incident(db, load_ontology(), scene["alert"])["nearby"]
    assert [item["flight_id"] for item in nearby] == [scene["nearby_flight"]]
    assert nearby[0]["drone"]["callsign"] == "BRAVO"
    assert nearby[0]["closest_m"] == pytest.approx(500, abs=5)
    assert nearby[0]["alert_ids"] == [scene["nearby_alert"]]
    assert nearby[0]["track"]
    assert "heading_deg" in nearby[0]["track"][0]


def test_unknown_alert_gives_none(db):
    assert load_incident(db, load_ontology(), 999_999) is None
