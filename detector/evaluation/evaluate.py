"""Measure the detector against the answer key, and write docs/METRICS.md.

Run from the project root:
    python -m detector.evaluation.evaluate            print the results
    python -m detector.evaluation.evaluate --write    also save them
    python -m detector.evaluation.evaluate --check    fail if they got worse (CI)

Three separate sets of flights are used, each with its own seed: one to train,
one to set the alert threshold, and one to test. Results come only from the
last, which nothing was tuned on.
"""

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from detector.check import check_rules, merge
from detector.evaluation.dataset import make_cases
from detector.evaluation.held_out import held_out_table
from detector.model import check_flight_model
from detector.train import train_default

METRICS_FILE = Path(__file__).resolve().parents[2] / "docs" / "METRICS.md"
MARKER = "<!-- Everything below this line is written by detector.evaluation.evaluate -->"
TEST_SEED = 9000
FLIGHTS_PER_KIND = 200
KINDS = [
    (),
    ("jump",),
    ("drift",),
    ("blackout",),
    ("degraded",),
    ("unauthorized",),
    ("odd_sequence",),
    ("jump", "degraded"),
]
SYSTEMS = ["rules", "model", "both"]
# CI fails below this recall for any kind of attack, or above this false alarm rate.
MIN_RECALL = 0.95
MAX_FALSE_ALARM_RATE = 0.12


@dataclass
class Tally:
    attacks: int = 0
    caught: int = 0
    findings: int = 0
    correct: int = 0  # findings that overlap a real attack
    clean_flights: int = 0
    false_alarms: int = 0  # clean flights with at least one finding
    by_kind: dict = field(default_factory=dict)  # kind: [attacks, caught]

    def add(self, other):
        for name in ("attacks", "caught", "findings", "correct", "clean_flights", "false_alarms"):
            setattr(self, name, getattr(self, name) + getattr(other, name))
        self.by_kind.update(other.by_kind)

    recall = property(lambda self: self.caught / self.attacks)
    precision = property(lambda self: self.correct / self.findings if self.findings else 0.0)
    false_alarm_rate = property(lambda self: self.false_alarms / self.clean_flights)


def hits(finding, attack) -> bool:
    """A finding counts only if it is at the right time and names the right type."""
    return (
        finding.alert_type == attack.attack_type
        and finding.window_start <= attack.ended_at
        and finding.window_end >= attack.started_at
    )


def measure(job) -> dict[str, Tally]:
    """Run every system on one kind of flight."""
    techniques, model = job
    cases = make_cases(techniques, FLIGHTS_PER_KIND, TEST_SEED)
    by_rules = [check_rules(case.flight) for case in cases]
    by_model = [check_flight_model(case.flight, model) for case in cases]
    found = {
        "rules": by_rules,
        "model": by_model,
        "both": [merge(r, m) for r, m in zip(by_rules, by_model)],
    }
    results = {}
    for system, per_flight in found.items():
        tally = Tally()
        for case, findings in zip(cases, per_flight):
            tally.findings += len(findings)
            tally.correct += sum(any(hits(f, a) for a in case.attacks) for f in findings)
            tally.attacks += len(case.attacks)
            tally.caught += sum(any(hits(f, a) for f in findings) for a in case.attacks)
            if not case.attacks:
                tally.clean_flights += 1
                tally.false_alarms += bool(findings)
        if techniques:
            tally.by_kind[" + ".join(techniques)] = [tally.attacks, tally.caught]
        results[system] = tally
    return results


def evaluate(model):
    """Return the totals for each system, and the held-out table."""
    totals = {system: Tally() for system in SYSTEMS}
    with ProcessPoolExecutor(max_workers=4) as pool:
        held_out = held_out_table(model, pool)
        for results in pool.map(measure, [(kind, model) for kind in KINDS]):
            for system, tally in results.items():
                totals[system].add(tally)
        return totals, held_out()


def as_table(rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(row) + " |" for row in rows]
    lines.insert(1, "|" + "---|" * len(rows[0]))
    return "\n".join(lines)


def report(totals: dict[str, Tally], held_out: str) -> str:
    names = {"rules": "Rules", "model": "Isolation Forest", "both": "Both together"}
    overall = [["Detector", "Precision", "Recall", "False alarm rate"]]
    for system in SYSTEMS:
        t = totals[system]
        overall.append(
            [names[system], f"{t.precision:.1%}", f"{t.recall:.1%}", f"{t.false_alarm_rate:.1%}"]
        )
    kinds = [["Attack", "Rules", "Isolation Forest", "Both together"]]
    for kind in totals["rules"].by_kind:
        row = [kind]
        for system in SYSTEMS:
            attacks, caught = totals[system].by_kind[kind]
            row.append(f"{caught / attacks:.1%}")
        kinds.append(row)
    return "\n\n".join(
        [
            "### Overall",
            as_table(overall),
            "### Recall for each attack",
            as_table(kinds),
            "### Attacks the model was never shown",
            held_out,
        ]
    )


def failures(totals: dict[str, Tally]) -> list[str]:
    both = totals["both"]
    problems = [
        f"recall on {kind} is {caught / attacks:.1%}, below {MIN_RECALL:.0%}"
        for kind, (attacks, caught) in both.by_kind.items()
        if caught / attacks < MIN_RECALL
    ]
    if both.false_alarm_rate > MAX_FALSE_ALARM_RATE:
        problems.append(
            f"false alarm rate is {both.false_alarm_rate:.1%}, above {MAX_FALSE_ALARM_RATE:.0%}"
        )
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure the detector.")
    parser.add_argument("--write", action="store_true", help="save the results in docs/")
    parser.add_argument("--check", action="store_true", help="fail if results got worse")
    args = parser.parse_args()

    model = train_default()
    totals, held_out = evaluate(model)
    text = report(totals, as_table(held_out))
    print(text)
    if args.write:
        kept = METRICS_FILE.read_text(encoding="utf-8").split(MARKER)[0]
        METRICS_FILE.write_text(f"{kept}{MARKER}\n\n{text}\n", encoding="utf-8")
        print(f"\nSaved to {METRICS_FILE.name}.")
    if args.check:
        problems = failures(totals)
        for problem in problems:
            print(f"FAILED: {problem}")
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
