"""Try the detector on real aircraft routes, with jumps added to half of them.

Run from the project root, after recording some routes:
    python -m detector.evaluation.real_aircraft --write
"""

import argparse
from pathlib import Path

from detector.check import check_rules
from detector.model import check_flight_model
from detector.train import START, to_flight_data, train_default
from simulator.opensky import MAX_SPEED_MPS, real_flights

OUTPUT = Path(__file__).resolve().parents[2] / "docs" / "REAL_AIRCRAFT.md"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()

    usable = len(real_flights(10_000, 0, 1, START))
    attacked = usable // 2
    flights = real_flights(usable, attacked, 1, START)
    model = train_default()
    lines = ["| Detector | Jumps caught | False alarms on clean routes |", "|---|---|---|"]
    for name, check in {
        "Speed rule": check_rules,
        "Isolation Forest, trained on drones": lambda f: check_flight_model(f, model),
    }.items():
        caught = alarms = 0
        for flight in flights:
            findings = check(to_flight_data(flight, MAX_SPEED_MPS))
            if flight.attacks:
                attack = flight.attacks[0]
                caught += any(
                    f.alert_type == "gps_spoofing"
                    and f.window_start <= attack.ended_at
                    and f.window_end >= attack.started_at
                    for f in findings
                )
            else:
                alarms += bool(findings)
        lines.append(f"| {name} | {caught} of {attacked} | {alarms} of {usable - attacked} |")
    table = "\n".join(lines)
    print(table)
    if args.write:
        OUTPUT.write_text(
            "# Real aircraft results\n\nWritten by `python -m detector.evaluation.real_aircraft "
            f"--write` from {usable} routes recorded from the [OpenSky Network]"
            "(https://opensky-network.org) near Frankfurt. These are real aircraft, not drones. "
            "The jumps (2 to 5 km) are simulated.\n\n" + table + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
