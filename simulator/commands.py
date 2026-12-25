"""The commands sent to a drone, normal and hostile.

A normal flight follows a procedure: arm, take off, fly waypoints, and pause
before going home. An attacker either sends commands from a transmitter nobody
knows, or copies a trusted name but breaks the procedure.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from random import Random

from simulator.flight import FLIGHT_SECONDS, Attack

TRUSTED = ("ground_station", "mission_planner")
RETURN_CHANCE = 0.3
# Now and then an operator skips the pause because something is wrong. It looks
# just like an attack, so some false alarms are unavoidable. That is realistic.
EMERGENCY_CHANCE = 0.03


@dataclass(frozen=True)
class SimCommand:
    issued_at: datetime
    command_type: str
    source: str


def normal_commands(rng: Random, started_at: datetime) -> tuple[list[SimCommand], int | None]:
    """Return a flight's commands, and the second it was sent home, if it was."""

    def at(second, command_type, source="ground_station"):
        return SimCommand(started_at + timedelta(seconds=second), command_type, source)

    commands = [at(-10, "arm"), at(-5, "takeoff")]
    emergency = rng.random() < EMERGENCY_CHANCE
    returns = emergency or rng.random() < RETURN_CHANCE
    home_at = rng.randint(200, 270) if returns else None
    last = (home_at or FLIGHT_SECONDS) - 10

    second = rng.randint(5, 40)
    while second < last:
        commands.append(at(second, "set_waypoint", rng.choice(TRUSTED)))
        if rng.random() < 0.1 and second + 9 < last:
            commands += [at(second + 3, "pause_mission"), at(second + 8, "resume_mission")]
        second += rng.randint(25, 70)
    if home_at is not None:
        if not emergency:
            commands.append(at(home_at - 4, "pause_mission"))
        commands.append(at(home_at, "return_to_home"))
    return commands, home_at


def attack_commands(
    rng: Random,
    commands: list[SimCommand],
    started_at: datetime,
    technique: str,
    start: int | None = None,
) -> tuple[list[SimCommand], Attack, int | None]:
    """Add hostile commands. Also return the second the drone obeys and turns home."""
    if start is None:
        start = rng.randint(60, 180)
    if technique == "unauthorized":
        source = f"unknown-{rng.randrange(16**4):04x}"
        hostile = rng.choice([["return_to_home"], ["set_waypoint", "return_to_home"]])
    else:
        source = "ground_station"  # a forged name, so only the order gives it away
        hostile = rng.choice(
            [["return_to_home"], ["return_to_home", "set_waypoint", "return_to_home"], ["disarm"]]
        )

    begins_at = started_at + timedelta(seconds=start)
    added = [
        SimCommand(begins_at + timedelta(seconds=2 * index), command_type, source)
        for index, command_type in enumerate(hostile)
    ]
    # The hijacked drone stops following its mission, so the rest is never sent.
    kept = [command for command in commands if command.issued_at < begins_at]
    attack = Attack("command_attack", technique, begins_at, added[-1].issued_at)
    # A drone in the air refuses to disarm, so that one changes nothing.
    turns_home = start if "return_to_home" in hostile else None
    return kept + added, attack, turns_home
