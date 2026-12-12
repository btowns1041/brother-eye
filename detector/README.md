# detector

**Job:** read telemetry, decide what looks wrong, and write ranked alerts.

**Belongs here:** detection rules, distance and speed calculations, features,
model training, scoring, and evaluation code.

**Does not belong here:** creating telemetry, HTTP routes, or approving alerts.

**Key rule:** detection code never reads ground-truth labels. Each alert should
say why it fired, so an operator can judge it.

**By phase**
- Phase 1: rules, such as a speed no drone could reach
- Phase 2: Isolation Forest compared with the rules on precision, recall and
  false alarm rate
- Phase 3: jamming and command attacks, with results per attack type
- Phase 4: C++ version of the hot loop, with benchmarks
