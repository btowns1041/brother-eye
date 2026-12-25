# Metrics

How well the detector finds attacks on simulated flights it was never trained or
tuned on: 200 flights for each attack, and 200 clean ones for the false alarm
rate. All of the data is simulated, so expect lower numbers in real life.

- **Precision:** of the alerts raised, how many were real attacks?
- **Recall:** of the real attacks, how many were caught?
- **False alarm rate:** how many clean flights raised an alert?

An alert counts only if it has the right time and the right attack type.

**What to notice**
- The rules miss every drift. The Isolation Forest misses most jumps and command
  attacks. Together they miss almost nothing, but raise more false alarms than
  either one alone.
- With 200 clean flights, the 6 % false alarm rate is an estimate: the true rate
  could be anywhere from about 3 % to 10 %.
- The command results are flattering: the simulator and the command rule share
  the same idea of normal procedure.
- In the last table, a random forest is excellent on attack types it was trained
  on and poor on a type it has never seen. The Isolation Forest is trained on
  normal flights only, so every type is new to it.

<!-- Everything below this line is written by detector.evaluation.evaluate -->

### Overall

| Detector | Precision | Recall | False alarm rate |
|---|---|---|---|
| Rules | 96.8% | 87.4% | 2.5% |
| Isolation Forest | 84.9% | 46.8% | 4.0% |
| Both together | 91.7% | 99.9% | 6.0% |

### Recall for each attack

| Attack | Rules | Isolation Forest | Both together |
|---|---|---|---|
| jump | 100.0% | 10.0% | 100.0% |
| drift | 0.0% | 99.5% | 99.5% |
| blackout | 100.0% | 59.5% | 100.0% |
| degraded | 100.0% | 100.0% | 100.0% |
| unauthorized | 100.0% | 8.5% | 100.0% |
| odd_sequence | 99.5% | 5.5% | 99.5% |
| jump + degraded | 100.0% | 45.5% | 100.0% |

### Attacks the model was never shown

| Attack type | Random forest, trained on it | Random forest, type held out | Isolation Forest |
|---|---|---|---|
| GPS spoofing | 100.0% | 4.5% | 76.5% |
| Jamming | 100.0% | 12.0% | 84.0% |
| Command attack | 99.5% | 3.5% | 27.5% |
