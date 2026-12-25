"""Train the Isolation Forest on simulated normal flights and save it.

Run from the project root:  python -m detector.train

It needs no database and no attacks: it only learns what normal looks like.
"""

from datetime import UTC, datetime
from random import Random

from detector.data import Command, FlightData, Message, Telemetry
from detector.model import MODEL_FILE, Model, save, train
from simulator.run import DRONE_MAX_SPEED_MPS
from simulator.scenario import SimFlight, make_flight

START = datetime(2026, 1, 1, tzinfo=UTC)
FLIGHTS = 200
TRAIN_SEED = 100
TUNE_SEED = 200


def to_flight_data(flight: SimFlight, max_speed_mps: float = DRONE_MAX_SPEED_MPS) -> FlightData:
    """Keep only what the detector may know: nothing about attacks."""
    return FlightData(
        max_speed_mps=max_speed_mps,
        reports=[
            Telemetry(p.recorded_at, p.latitude, p.longitude, p.speed_mps, p.heading_deg)
            for p in flight.points
        ],
        messages=[Message(p.sequence, p.recorded_at, p.received_at) for p in flight.points],
        commands=[Command(c.issued_at, c.command_type, c.source) for c in flight.commands],
    )


def normal_flights(count: int, seed: int) -> list[FlightData]:
    # A separate seed for each flight, so asking for more never changes the rest.
    return [
        to_flight_data(make_flight(Random(f"{seed}/normal/{number}"), START))
        for number in range(count)
    ]


def train_default() -> Model:
    return train(normal_flights(FLIGHTS, TRAIN_SEED), normal_flights(FLIGHTS, TUNE_SEED))


def main():
    model = train_default()
    save(model)
    print(f"Trained on {FLIGHTS} normal flights and saved {MODEL_FILE.name}.")
    print(f"Alert threshold: {model.threshold:.3f}")


if __name__ == "__main__":
    main()
