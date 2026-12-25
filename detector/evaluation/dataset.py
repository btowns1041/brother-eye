"""Seeded flights with known answers, built in memory.

This folder is the only place where detection meets the answer key.
"""

from dataclasses import dataclass
from random import Random

from detector.data import FlightData
from detector.train import START, to_flight_data
from simulator.flight import Attack
from simulator.scenario import make_flight


@dataclass(frozen=True)
class Case:
    name: str  # the techniques used, or "normal"
    flight: FlightData  # all the detector is given
    attacks: list[Attack]  # the answer key


def make_cases(techniques: tuple[str, ...], count: int, seed: int) -> list[Case]:
    name = "+".join(techniques) or "normal"
    cases = []
    for number in range(count):
        flight = make_flight(Random(f"{seed}/{name}/{number}"), START, techniques)
        cases.append(Case(name, to_flight_data(flight), flight.attacks))
    return cases
