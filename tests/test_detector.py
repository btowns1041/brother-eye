from datetime import UTC, datetime
from pathlib import Path
from random import Random

from detector.rules import Report, check_flight
from detector.run import detect
from simulator.flight import fly, spoof
from simulator.run import DRONE_MAX_SPEED_MPS, simulate

START = datetime(2026, 1, 1, tzinfo=UTC)
DETECTOR_DIR = Path(__file__).resolve().parent.parent / "detector"


def reports(points):
    return [Report(p.recorded_at, p.latitude, p.longitude) for p in points]


def test_normal_flights_raise_nothing():
    for seed in range(200):
        points = fly(Random(seed), START)
        assert check_flight(reports(points), DRONE_MAX_SPEED_MPS) == []


def test_each_spoofed_flight_raises_one_alert_covering_the_attack():
    for seed in range(200):
        rng = Random(seed)
        points = spoof(rng, fly(rng, START))
        findings = check_flight(reports(points), DRONE_MAX_SPEED_MPS)

        assert len(findings) == 1
        finding = findings[0]
        attacked = [p.recorded_at for p in points if p.spoofed]
        assert finding.window_start <= attacked[0]
        assert attacked[-1] <= finding.window_end
        assert finding.score > 10
        assert "m/s" in finding.reason


def test_detect_saves_alerts_and_audit_entries(db):
    simulate(db, flights=6, attacks=2, seed=3)

    assert detect(db) == (6, 2)
    audit = db.execute("SELECT user_id, action FROM audit_log").fetchall()
    assert audit == [(None, "alert.raised")] * 2
    # A flight that already has alerts is not checked again.
    assert detect(db) == (4, 0)


def test_detector_never_reads_the_answer_key():
    for path in DETECTOR_DIR.glob("*.py"):
        code = path.read_text(encoding="utf-8")
        # The docstring in run.py names the table to warn against it.
        code = code.replace("It must never read attack_labels", "")
        assert "attack_labels" not in code, path.name
        assert "attack_windows" not in code, path.name
