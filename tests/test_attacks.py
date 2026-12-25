"""The simulator's jamming and command attacks, and the detector's answers to them."""

from datetime import timedelta
from random import Random

import pytest

from detector.check import check_all, check_rules
from detector.command_rules import check_commands
from detector.data import Command, FlightData, Message
from detector.evaluation.dataset import make_cases
from detector.features import NAMES, flight_features
from detector.link_rules import check_link
from detector.model import check_flight_model, load, save, train
from detector.train import START, normal_flights, train_default
from simulator.run import plan_attacks, simulate
from simulator.scenario import TECHNIQUES, make_flight


@pytest.fixture(scope="module")
def model():
    return train_default()


def at(seconds):
    return START + timedelta(seconds=seconds)


def messages(numbers, delay=0.1):
    return [Message(n, at(n), at(n + delay)) for n in numbers]


def commands(*items):
    return [Command(at(10 * i), kind, source) for i, (kind, source) in enumerate(items)]


# Simulator


def test_same_seed_gives_the_same_attacked_flight():
    for name in TECHNIQUES:
        assert make_flight(Random(3), START, (name,)) == make_flight(Random(3), START, (name,))


def test_jamming_loses_reports_only_while_it_lasts():
    for seed in range(30):
        flight = make_flight(Random(seed), START, ("blackout",))
        attack = flight.attacks[0]
        assert not any(attack.started_at <= p.recorded_at < attack.ended_at for p in flight.points)
        sequence = [p.sequence for p in flight.points]
        assert sequence == sorted(sequence)
        assert len(flight.points) > 240


def test_unauthorized_commands_come_from_an_unknown_source():
    flight = make_flight(Random(1), START, ("unauthorized",))
    hostile = [c for c in flight.commands if c.issued_at >= flight.attacks[0].started_at]
    assert hostile and all(c.source.startswith("unknown-") for c in hostile)


def test_combined_attacks_are_both_labelled():
    flight = make_flight(Random(1), START, ("jump", "degraded"))
    assert {a.attack_type for a in flight.attacks} == {"gps_spoofing", "jamming"}


def test_each_flight_gets_at_most_one_plan():
    plan = plan_attacks(Random(1), 8, 2, 2, 2, 1, 1)
    assert len(plan) == 8


def test_simulate_saves_messages_commands_and_answer_key(db):
    simulate(db, flights=4, attacks=0, seed=1, jams=2, command_attacks=2)

    def count(table):
        return db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]

    assert count("telemetry_messages") == count("positions")
    assert count("commands") > 8
    kinds = db.execute("SELECT attack_type, count(*) FROM attack_windows GROUP BY 1 ORDER BY 1")
    assert kinds.fetchall() == [("command_attack", 2), ("jamming", 2)]


# Link rule


def test_short_gaps_are_not_jamming():
    assert check_link(messages([*range(50), *range(55, 100)])) == []


def test_long_silence_is_jamming():
    findings = check_link(messages([*range(50), *range(70, 120)]))
    assert len(findings) == 1
    assert findings[0].alert_type == "jamming"
    assert "No reports for 21 s" in findings[0].reason


def test_slow_reports_are_jamming():
    findings = check_link(messages(range(60), delay=1.5))
    assert len(findings) == 1
    assert "late on average" in findings[0].reason


def test_empty_link_log_is_fine():
    assert check_link([]) == []


# Command rule


def test_normal_procedure_is_fine():
    steps = ["arm", "takeoff", "set_waypoint", "pause_mission", "return_to_home", "land"]
    assert check_commands(commands(*[(s, "ground_station") for s in steps])) == []


def test_unknown_source_is_flagged():
    findings = check_commands(
        commands(("arm", "ground_station"), ("takeoff", "ground_station"), ("set_waypoint", "x"))
    )
    assert len(findings) == 1
    assert "unknown source, x" in findings[0].reason


def test_sudden_return_home_is_flagged():
    steps = ["arm", "takeoff", "set_waypoint", "return_to_home"]
    findings = check_commands(commands(*[(s, "ground_station") for s in steps]))
    assert [f.score for f in findings] == [5.0]


# Features and model


def test_features_have_no_gaps_or_infinities():
    import numpy as np

    for name in TECHNIQUES:
        for case in make_cases((name,), 10, 5):
            times, rows = flight_features(case.flight)
            assert rows.shape == (len(times), len(NAMES))
            assert np.isfinite(rows).all()


def test_features_survive_repeated_and_missing_reports():
    flight = make_cases((), 1, 5)[0].flight
    doubled = FlightData(20, [r for r in flight.reports for _ in range(2)])
    assert len(flight_features(doubled)[0]) == len(flight.reports) - 1
    assert flight_features(FlightData(20, flight.reports[:1]))[0] == []


def test_model_catches_the_drift_the_rules_miss(model):
    cases = make_cases(("drift",), 40, 5)
    assert not any(f.alert_type == "gps_spoofing" for c in cases for f in check_rules(c.flight))
    caught = [
        any(f.alert_type == "gps_spoofing" for f in check_flight_model(c.flight, model))
        for c in cases
    ]
    assert sum(caught) >= 38


def test_model_is_quiet_on_most_normal_flights(model):
    alarms = [bool(check_flight_model(c.flight, model)) for c in make_cases((), 100, 5)]
    assert sum(alarms) <= 10


def test_one_attack_does_not_raise_two_alerts_for_the_same_moment(model):
    for case in make_cases(("jump",), 20, 5):
        findings = check_all(case.flight, model)
        rules = [f for f in findings if f.raised_by == "rules"]
        for extra in (f for f in findings if f.raised_by == "model"):
            assert all(
                extra.window_start > f.window_end or extra.window_end < f.window_start
                for f in rules
                if f.alert_type == extra.alert_type
            )


def test_two_attacks_at_once_raise_both_alerts():
    for case in make_cases(("jump", "degraded"), 20, 5):
        kinds = {f.alert_type for f in check_rules(case.flight)}
        assert {"gps_spoofing", "jamming"} <= kinds


def test_training_is_repeatable_and_survives_saving(tmp_path):
    flights = normal_flights(12, 1)
    first, second = train(flights, flights), train(flights, flights)
    assert first.threshold == second.threshold
    save(first, tmp_path / "model.joblib")
    assert load(tmp_path / "model.joblib").threshold == first.threshold
