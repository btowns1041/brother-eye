"""What the detector knows about a flight. There is no label in here."""

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class Telemetry:
    """One stored position report."""

    recorded_at: datetime
    latitude: float
    longitude: float
    # Measured on board by the flight controller, so faking GPS leaves them true.
    speed_mps: float
    heading_deg: float


@dataclass(frozen=True)
class Message:
    """One report as the radio link saw it."""

    sequence_number: int
    sent_at: datetime
    received_at: datetime


@dataclass(frozen=True)
class Command:
    issued_at: datetime
    command_type: str
    source: str


@dataclass(frozen=True)
class FlightData:
    max_speed_mps: float
    reports: list[Telemetry]
    messages: list[Message] = field(default_factory=list)
    commands: list[Command] = field(default_factory=list)
