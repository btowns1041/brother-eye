# Metrics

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
