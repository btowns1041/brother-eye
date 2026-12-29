# detector

**Job:** read telemetry, decide what looks wrong, and write ranked alerts.

**Belongs here:** detection rules, distance and speed calculations, features,
model training, scoring, and evaluation code.

**Does not belong here:** creating telemetry, HTTP routes, or approving alerts.

**Key rule:** detection code never reads ground-truth labels. Each alert should
say why it fired, so an operator can judge it.

**Files**
- `rules.py`, `link_rules.py`, `command_rules.py`: one rule for each attack type
- `findings.py`: what a check reports, and joining nearby trouble into one alert
- `features.py`: turns a flight into numbers for the model
- `model.py`, `train.py`: the Isolation Forest
- `check.py`: runs everything on one flight and merges duplicates
- `run.py`: reads flights from the database and saves alerts
- `geo.py`: distances, using C++ when it is built
- `evaluation/`: the only place that reads the answer key

After changing `features.py` or `model.py`, run `python -m detector.train`.
