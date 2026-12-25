"""Put one whole flight together: its path, commands, radio link and attacks.

Used both to fill the database and to build evaluation data in memory, so the
detector is measured on exactly the kind of flight it sees in the app.
"""

from dataclasses import dataclass
from datetime import datetime
from random import Random

from simulator.commands import SimCommand, attack_commands, normal_commands
from simulator.flight import Attack, Point, drift, fly, spoof
from simulator.link import jam, normal_link

# Every way to attack a flight, and the attack type it belongs to.
TECHNIQUES = {
    "jump": "gps_spoofing",
    "drift": "gps_spoofing",
    "blackout": "jamming",
    "degraded": "jamming",
    "unauthorized": "command_attack",
    "odd_sequence": "command_attack",
}


@dataclass(frozen=True)
class SimFlight:
    points: list[Point]
    commands: list[SimCommand]
    attacks: list[Attack]  # the answer key; empty for a normal flight


def make_flight(
    rng: Random,
    started_at: datetime,
    techniques: tuple[str, ...] = (),
    start: int | None = None,
) -> SimFlight:
    """Simulate one flight, attacked in each of the ways named.

    start fixes the second the attacks begin. Leave it out for a random one.
    """
    attacks = []
    commands, home_at = normal_commands(rng, started_at)
    for name in techniques:
        if TECHNIQUES[name] == "command_attack":
            commands, attack, turns_home = attack_commands(rng, commands, started_at, name, start)
            attacks.append(attack)
            # An earlier genuine return cannot happen: attacks start before it.
            home_at = turns_home

    points = fly(rng, started_at, home_at)
    for name in techniques:
        if TECHNIQUES[name] == "gps_spoofing":
            points = (spoof if name == "jump" else drift)(rng, points, start)
            faked = [point.recorded_at for point in points if point.spoofed]
            attacks.append(Attack("gps_spoofing", name, faked[0], faked[-1]))

    points = normal_link(rng, points)
    for name in techniques:
        if TECHNIQUES[name] == "jamming":
            points, attack = jam(rng, points, name, start)
            attacks.append(attack)
    return SimFlight(points, commands, attacks)
