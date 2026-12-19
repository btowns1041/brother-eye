# simulator

**Job:** pretend to be a fleet of drones. Create flights, send telemetry, and
inject attacks on purpose.

**Belongs here:** flight paths, telemetry generation, attack injection, random
seeds so a run can be repeated exactly.

**Does not belong here:** deciding whether something is an attack. That is the
detector's job.

**Key rule:** record which points were attacked (the ground truth), but keep it
away from the detector. It exists only to measure detection accuracy.

**By phase**
- Phase 1: normal flights and GPS spoofing (sudden jumps)
- Phase 2: slow GPS drift, which the speed rule cannot see
- Phase 3: jamming and command attacks
- Phase 4: OpenSky aircraft routes as a base, cached locally
