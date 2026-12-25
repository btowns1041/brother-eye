# Real aircraft results

Written by `python -m detector.evaluation.real_aircraft --write` from 16 routes recorded from the [OpenSky Network](https://opensky-network.org) near Frankfurt. These are real aircraft, not drones. The jumps (2 to 5 km) are simulated.

| Detector | Jumps caught | False alarms on clean routes |
|---|---|---|
| Speed rule | 8 of 8 | 0 of 8 |
| Isolation Forest, trained on drones | 8 of 8 | 8 of 8 |
