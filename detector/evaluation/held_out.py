"""What happens when an attack appears that nobody trained for?

The Isolation Forest never sees an attack, so every attack is new to it. To
show why that matters, this compares it with a random forest, which learns
from labelled examples. The random forest is trained twice for each attack
type: once with examples of it, and once with that type held out.
"""

from datetime import timedelta

import numpy as np
from sklearn.ensemble import RandomForestClassifier

from detector.evaluation.dataset import make_cases
from detector.features import LINK_WINDOW_S, flight_features
from detector.model import FALSE_ALARM_TARGET, flight_peaks
from simulator.scenario import TECHNIQUES

TRAIN_SEED = 7000
TUNE_SEED = 7500
TEST_SEED = 9000
LOOK_BACK = timedelta(seconds=LINK_WINDOW_S)
FLIGHTS = 60  # of each technique, for training
TEST_FLIGHTS = 100
TYPES = {"gps_spoofing": "GPS spoofing", "jamming": "Jamming", "command_attack": "Command attack"}


def labelled_rows(techniques, count, seed):
    """Feature rows, and whether each fell inside an attack."""
    rows, labels = [], []
    for case in make_cases(techniques, count, seed):
        times, values = flight_features(case.flight)
        rows.append(values)
        # The features look back 20 seconds, so an attack still shows for that long
        # after it ends. After a blackout, that is the only time it shows at all.
        labels += [
            any(a.started_at <= t <= a.ended_at + LOOK_BACK for a in case.attacks) for t in times
        ]
    return np.vstack(rows), np.array(labels)


def peaks_of(score, techniques, count, seed):
    return flight_peaks(score, [case.flight for case in make_cases(techniques, count, seed)])


def recall_at_same_false_alarms(score, attack_type) -> float:
    """Share of attacked flights caught, with the threshold set as the model's is."""
    threshold = np.quantile(peaks_of(score, (), 200, TUNE_SEED), 1 - FALSE_ALARM_TARGET)
    names = [name for name, kind in TECHNIQUES.items() if kind == attack_type]
    peaks = [p for name in names for p in peaks_of(score, (name,), TEST_FLIGHTS, TEST_SEED)]
    return float(np.mean(np.array(peaks) > threshold))


def one_type(job) -> list[str]:
    attack_type, model = job
    normal = labelled_rows((), 3 * FLIGHTS, TRAIN_SEED)
    examples = {name: labelled_rows((name,), FLIGHTS, TRAIN_SEED) for name in TECHNIQUES}

    def forest_recall(names):
        sets = [normal] + [examples[name] for name in names]
        forest = RandomForestClassifier(
            n_estimators=60, min_samples_leaf=5, max_samples=0.25,
            class_weight="balanced", random_state=0,
        )
        forest.fit(np.vstack([s[0] for s in sets]), np.concatenate([s[1] for s in sets]))
        return recall_at_same_false_alarms(
            lambda rows: forest.predict_proba(rows)[:, 1], attack_type
        )

    others = [name for name, kind in TECHNIQUES.items() if kind != attack_type]
    values = [
        forest_recall(list(TECHNIQUES)),
        forest_recall(others),
        recall_at_same_false_alarms(model.scores, attack_type),
    ]
    return [TYPES[attack_type]] + [f"{value:.1%}" for value in values]


def held_out_table(model, pool):
    """Start the work in pool, and return a function that waits for the table."""
    head = [
        "Attack type",
        "Random forest, trained on it",
        "Random forest, type held out",
        "Isolation Forest",
    ]
    rows = pool.map(one_type, [(kind, model) for kind in TYPES])
    return lambda: [head, *rows]
