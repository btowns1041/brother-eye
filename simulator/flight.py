"""Make up drone flights, and fake the GPS on some of them."""

import math
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from random import Random

METERS_PER_DEGREE = 111_320  # one degree of latitude
BASE_LATITUDE = 40.0
BASE_LONGITUDE = -100.0
FLIGHT_SECONDS = 300


@dataclass(frozen=True)
class Point:
    """One GPS report from a drone."""

    recorded_at: datetime
    received_at: datetime
    latitude: float
    longitude: float
    altitude_m: float
    speed_mps: float
    heading_deg: float
    spoofed: bool = False
    # How it was faked: "jump" or "drift". Saved with the label, for evaluation.
    technique: str | None = None


def move(latitude, longitude, distance_m, heading_deg):
    """Return the position after travelling a distance in one direction."""
    heading = math.radians(heading_deg)
    north_m = distance_m * math.cos(heading)
    east_m = distance_m * math.sin(heading)
    # Lines of longitude get closer together away from the equator.
    meters_per_degree_east = METERS_PER_DEGREE * math.cos(math.radians(latitude))
    return (
        latitude + north_m / METERS_PER_DEGREE,
        longitude + east_m / meters_per_degree_east,
    )


def fly(rng: Random, started_at: datetime) -> list[Point]:
    """Return a normal flight with one GPS report per second."""
    latitude = BASE_LATITUDE + rng.uniform(-0.02, 0.02)
    longitude = BASE_LONGITUDE + rng.uniform(-0.02, 0.02)
    altitude_m = rng.uniform(50, 120)
    speed_mps = rng.uniform(8, 15)
    heading_deg = rng.uniform(0, 360)

    points = []
    for second in range(FLIGHT_SECONDS):
        heading_deg = (heading_deg + rng.gauss(0, 3)) % 360
        speed_mps = min(max(speed_mps + rng.gauss(0, 0.3), 5), 18)
        latitude, longitude = move(latitude, longitude, speed_mps, heading_deg)

        # Real GPS is always slightly wrong, so report a spot about 1 m away.
        seen_latitude, seen_longitude = move(
            latitude, longitude, rng.gauss(0, 1), rng.uniform(0, 360)
        )
        recorded_at = started_at + timedelta(seconds=second)
        points.append(
            Point(
                recorded_at=recorded_at,
                received_at=recorded_at + timedelta(milliseconds=rng.uniform(50, 200)),
                latitude=seen_latitude,
                longitude=seen_longitude,
                altitude_m=altitude_m,
                speed_mps=speed_mps,
                heading_deg=heading_deg,
            )
        )
    return points


def spoof(rng: Random, points: list[Point]) -> list[Point]:
    """Return a copy of the flight with 30 to 60 seconds of faked positions."""
    start = rng.randint(60, 180)
    end = start + rng.randint(30, 60)
    distance_m = rng.uniform(300, 800)
    direction_deg = rng.uniform(0, 360)

    result = []
    for index, point in enumerate(points):
        if start <= index < end:
            latitude, longitude = move(
                point.latitude, point.longitude, distance_m, direction_deg
            )
            point = replace(
                point, latitude=latitude, longitude=longitude, spoofed=True, technique="jump"
            )
        result.append(point)
    return result


def drift(rng: Random, points: list[Point]) -> list[Point]:
    """Return a copy with the reported position pulled slowly away, then back.

    The fake position moves at most a few metres a second relative to the real
    one, so no single step looks impossibly fast and the speed rule cannot see
    it. Only latitude and longitude change: the reported speed and heading come
    from the drone's flight controller, not GPS, so they stay true. The gap
    between the two is what a model can learn to notice.
    """
    start = rng.randint(40, 120)
    half = rng.randint(45, 75)  # seconds pulling away, then as many coming back
    rate_mps = rng.uniform(3, 5)
    direction_deg = rng.uniform(0, 360)

    result = []
    for index, point in enumerate(points):
        step = index - start
        if 0 <= step < 2 * half:
            # rate, 2 x rate, ... up to half x rate, then back down to rate.
            distance_m = rate_mps * min(step + 1, 2 * half - step)
            latitude, longitude = move(point.latitude, point.longitude, distance_m, direction_deg)
            point = replace(
                point, latitude=latitude, longitude=longitude, spoofed=True, technique="drift"
            )
        result.append(point)
    return result
