# simulator

**Job:** pretend to be a fleet of drones. Create flights, send telemetry, and
inject attacks on purpose.

**Belongs here:** flight paths, telemetry generation, attack injection, random
seeds so a run can be repeated exactly.

**Does not belong here:** deciding whether something is an attack. That is the
detector's job.

**Key rule:** record which points were attacked (the ground truth), but keep it
away from the detector. It exists only to measure detection accuracy.

**Files**
- `flight.py`: flight paths, jumps and drifts
- `link.py`: lost and late reports, and jamming
- `commands.py`: normal and hostile commands
- `scenario.py`: puts one whole flight together
- `opensky.py`: real aircraft routes, recorded once and kept in `data/`

**OpenSky:** the recording stays on your computer and out of git, because the
data is free for research but not ours to hand out. See
Schäfer et al., "Bringing Up OpenSky" (IPSN 2014).
