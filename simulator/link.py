"""The radio link: how reports get lost or delayed, normally and when jammed.

A lost report never arrives, so it is simply missing. The gap it leaves in the
sequence numbers is the only trace, just as with a real radio.
"""

from dataclasses import replace
from datetime import timedelta
from random import Random

from simulator.flight import Attack, Point

NORMAL_LOSS = 0.01
# Some ordinary flights pass behind a hill or building for a few seconds. A
# detector that calls every short gap "jamming" would cry wolf on these.
DEAD_ZONE_CHANCE = 0.1
DEAD_ZONE_SECONDS = (3, 5)


def add_delay(point: Point, seconds: float) -> Point:
    return replace(point, received_at=point.received_at + timedelta(seconds=seconds))


def normal_link(rng: Random, points: list[Point]) -> list[Point]:
    """Lose about 1 % of reports, and sometimes a few in a row."""
    dead = range(0)
    if rng.random() < DEAD_ZONE_CHANCE:
        start = rng.randint(20, len(points) - 20)
        dead = range(start, start + rng.randint(*DEAD_ZONE_SECONDS))

    received = []
    for index, point in enumerate(points):
        lost = rng.random() < NORMAL_LOSS
        slow = rng.random() < 0.01  # a rare hiccup of up to half a second
        extra = rng.uniform(0.1, 0.5) if slow else 0
        if not lost and index not in dead:
            received.append(add_delay(point, extra))
    return received


def jam(
    rng: Random, points: list[Point], technique: str, start: int | None = None
) -> tuple[list[Point], Attack]:
    """Jam the link for a while.

    "blackout" loses every report for 12 to 40 seconds. "degraded" lasts longer
    but lets some through: 35 to 65 % are lost, and the rest arrive later and
    later as the radio keeps retrying.
    """
    if start is None:
        start = rng.randint(60, 180)
    length = rng.randint(12, 40) if technique == "blackout" else rng.randint(40, 80)
    loss = 1.0 if technique == "blackout" else rng.uniform(0.35, 0.65)
    worst_delay = rng.uniform(1.0, 3.0)

    # Work from sequence numbers, because some reports may already be missing.
    begins_at = points[0].recorded_at + timedelta(seconds=start - points[0].sequence)
    attack = Attack("jamming", technique, begins_at, begins_at + timedelta(seconds=length))
    received = []
    for point in points:
        step = point.sequence - start
        if 0 <= step < length:
            if rng.random() < loss:
                continue
            point = add_delay(point, worst_delay * (step + 1) / length)
        received.append(point)
    return received, attack
