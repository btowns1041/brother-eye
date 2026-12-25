"""An Isolation Forest that learns what normal flights look like.

The forest splits the data at random, over and over. A normal row sits in a
crowd and takes many splits to separate from the rest. An unusual row is out on
its own and takes few. So a short path means "unusual", and nobody has to show
the model an attack first.
"""

from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest

from detector.data import FlightData
from detector.features import FEATURES, NAMES, flight_features
from detector.rules import Finding

MODEL_FILE = Path(__file__).resolve().parent / "model.joblib"
TREES = 200
# One odd second is usually noise, so wait for a few close together.
MIN_FLAGGED = 3
MERGE = timedelta(seconds=30)
# Of normal flights kept aside for tuning, the share that may still be flagged.
FALSE_ALARM_TARGET = 0.02

LABELS = {
    "gps_speed": ("GPS speed", "m/s"),
    "velocity_gap": ("GPS movement differs from the drone's own report by", "m/s"),
    "velocity_gap_avg": ("GPS movement steadily differs from the drone's own report by", "m/s"),
    "gap_s": ("Silence between reports", "s"),
    "loss": ("Share of reports lost", ""),
    "delay_s": ("Average report delay", "s"),
    "odd_commands": ("Unusual commands", "in 20 s"),
}


@dataclass
class Model:
    forest: IsolationForest
    typical: np.ndarray  # each feature's middle value on normal flights
    spread: np.ndarray  # how far normal flights stray from it
    threshold: float = 0.0  # scores above this are flagged

    def scores(self, rows: np.ndarray) -> np.ndarray:
        """How unusual each row is. Higher is stranger."""
        return -self.forest.score_samples(rows)


def peak(scores: np.ndarray) -> float:
    """The level a flight holds for MIN_FLAGGED rows: what the threshold is set on."""
    return float(np.sort(scores)[-MIN_FLAGGED]) if len(scores) >= MIN_FLAGGED else 0.0


def flight_peaks(score, flights: list[FlightData]) -> list[float]:
    """The peak of each flight. Scoring all rows in one go is far quicker."""
    rows = [flight_features(flight)[1] for flight in flights]
    ends = np.cumsum([len(r) for r in rows])[:-1]
    return [peak(part) for part in np.split(score(np.vstack(rows)), ends)]


def train(normal: list[FlightData], tuning: list[FlightData], seed: int = 0) -> Model:
    """Learn from normal flights, then set the threshold on other normal flights.

    Tuning on flights the forest has not seen matters: it knows its own training
    flights too well, so a threshold set on them would be too low.
    """
    rows = np.vstack([flight_features(flight)[1] for flight in normal])
    forest = IsolationForest(n_estimators=TREES, max_samples=1024, random_state=seed)
    forest.fit(rows)
    typical = np.median(rows, axis=0)
    # Constant columns, such as "no odd commands", would otherwise divide by 0.
    floor = np.array([1.0, 1.0, 0.5, 1.0, 0.05, 0.1, 0.5])
    spread = np.maximum(np.percentile(rows, 99.5, axis=0) - typical, floor)

    model = Model(forest, typical, spread)
    model.threshold = float(np.quantile(flight_peaks(model.scores, tuning), 1 - FALSE_ALARM_TARGET))
    return model


def explain(model: Model, rows: np.ndarray) -> tuple[str, str]:
    """Return (attack type, reason) from the column furthest from normal."""
    distance = (rows.max(axis=0) - model.typical) / model.spread
    index = int(np.argmax(distance))
    label, unit = LABELS[NAMES[index]]
    value = rows[:, index].max()
    shown = f"{value:.0%}" if NAMES[index] == "loss" else f"{value:.1f} {unit}"
    usual = model.typical[index]
    usual_shown = f"{usual:.0%}" if NAMES[index] == "loss" else f"{usual:.1f}"
    return FEATURES[NAMES[index]], f"{label} {shown} (normally about {usual_shown})."


def check_flight_model(flight: FlightData, model: Model) -> list[Finding]:
    """Group a flight's unusual rows into findings, worst first."""
    times, rows = flight_features(flight)
    if len(times) == 0:
        return []
    scores = model.scores(rows)
    groups: list[list[int]] = []
    for index in np.flatnonzero(scores > model.threshold):
        if groups and times[index] - times[groups[-1][-1]] <= MERGE:
            groups[-1].append(index)
        else:
            groups.append([index])

    findings = []
    for group in groups:
        if len(group) < MIN_FLAGGED:
            continue
        attack_type, reason = explain(model, rows[group])
        findings.append(
            Finding(
                window_start=times[group[0]],
                window_end=times[group[-1]],
                # Comparable to the rules: how many times over the limit.
                score=round(float(scores[group].max() / model.threshold), 2),
                reason=reason,
                alert_type=attack_type,
                raised_by="model",
            )
        )
    return sorted(findings, key=lambda finding: finding.score, reverse=True)


def save(model: Model, path: Path = MODEL_FILE) -> None:
    joblib.dump(model, path)


def load(path: Path = MODEL_FILE) -> Model:
    """Only load files you made yourself: loading one can run code inside it."""
    return joblib.load(path)
