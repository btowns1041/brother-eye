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
    # Counts up by one per report sent, so a missing number is a lost report.
    sequence: int = 0


@dataclass(frozen=True)
class Attack:
    """The answer key for one attack: what it was and when it happened."""

    attack_type: str  # "gps_spoofing", "jamming" or "command_attack"
    technique: str
    started_at: datetime
    ended_at: datetime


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


# How a survey or patrol drone flies: straight legs between waypoints, turning
# at a limited rate, so corners are rounded rather than sharp.
LEG_METERS = (400, 900)
TURN_RATE_DEG_PER_S = 20
CLIMB_RATE_MPS = 1.5
# Waypoints past this distance from the base point steer the drone back, so
# the fleet stays in one area and drones pass near each other.
AREA_RADIUS_M = 2500


def offset_m(from_lat, from_lon, to_lat, to_lon):
    """North and east metres from one point to another (fine over a few km)."""
    north = (to_lat - from_lat) * METERS_PER_DEGREE
    east = (to_lon - from_lon) * METERS_PER_DEGREE * math.cos(math.radians(from_lat))
    return north, east


def bearing_deg(from_lat, from_lon, to_lat, to_lon):
    """Compass direction from one point to another, clockwise from north."""
    north, east = offset_m(from_lat, from_lon, to_lat, to_lon)
    return math.degrees(math.atan2(east, north)) % 360


def next_waypoint(rng, latitude, longitude, heading_deg):
    """Where the next straight leg ends, and the altitude to fly it at."""
    north, east = offset_m(BASE_LATITUDE, BASE_LONGITUDE, latitude, longitude)
    if math.hypot(north, east) > AREA_RADIUS_M:
        # Head back towards the middle of the area, give or take.
        home = bearing_deg(latitude, longitude, BASE_LATITUDE, BASE_LONGITUDE)
        direction = home + rng.uniform(-45, 45)
    else:
        direction = heading_deg + rng.choice([-1, 1]) * rng.uniform(30, 120)
    waypoint = move(latitude, longitude, rng.uniform(*LEG_METERS), direction % 360)
    return waypoint, rng.uniform(50, 120)


def fly(rng: Random, started_at: datetime, home_at: int | None = None) -> list[Point]:
    """Return a normal flight with one GPS report per second.

    The drone flies straight to a waypoint, turns towards the next one at no
    more than TURN_RATE_DEG_PER_S, and climbs or descends gently between legs.
    Small gusts nudge its heading and speed. From second home_at, if given, it
    heads back to where it took off, as it does after a return-to-home command.
    """
    latitude = BASE_LATITUDE + rng.uniform(-0.02, 0.02)
    longitude = BASE_LONGITUDE + rng.uniform(-0.02, 0.02)
    launch = (latitude, longitude)
    altitude_m = rng.uniform(50, 120)
    cruise_mps = rng.uniform(8, 15)
    speed_mps = cruise_mps
    heading_deg = rng.uniform(0, 360)
    (target_lat, target_lon), target_alt = next_waypoint(rng, latitude, longitude, heading_deg)

    points = []
    for second in range(FLIGHT_SECONDS):
        if home_at is not None and second == home_at:
            target_lat, target_lon = launch
        north, east = offset_m(latitude, longitude, target_lat, target_lon)
        if math.hypot(north, east) < 2 * speed_mps:
            (target_lat, target_lon), target_alt = next_waypoint(
                rng, latitude, longitude, heading_deg
            )

        # Turn towards the waypoint, but only so fast: -180 to 180 degrees.
        wanted = bearing_deg(latitude, longitude, target_lat, target_lon)
        turn = (wanted - heading_deg + 540) % 360 - 180
        turn = max(-TURN_RATE_DEG_PER_S, min(TURN_RATE_DEG_PER_S, turn))
        heading_deg = (heading_deg + turn + rng.gauss(0, 0.5)) % 360
        # Slow down a little in a turn, then get back to cruise speed.
        target_speed = cruise_mps * (1 - 0.3 * abs(turn) / TURN_RATE_DEG_PER_S)
        speed_mps += max(-1.0, min(1.0, target_speed - speed_mps)) + rng.gauss(0, 0.1)
        speed_mps = min(max(speed_mps, 5), 18)
        altitude_m += max(-CLIMB_RATE_MPS, min(CLIMB_RATE_MPS, target_alt - altitude_m))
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
                altitude_m=round(altitude_m, 1),
                speed_mps=speed_mps,
                heading_deg=heading_deg,
                sequence=second,
            )
        )
    return points


def spoof(
    rng: Random,
    points: list[Point],
    start: int | None = None,
    jump_meters: tuple[float, float] = (300, 800),
) -> list[Point]:
    """Return a copy of the flight with 30 to 60 seconds of faked positions."""
    if start is None:
        start = rng.randint(60, 180)
    end = start + rng.randint(30, 60)
    distance_m = rng.uniform(*jump_meters)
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


def drift(rng: Random, points: list[Point], start: int | None = None) -> list[Point]:
    """Return a copy with the reported position pulled slowly away, then back.

    The fake position moves at most a few metres a second relative to the real
    one, so no single step looks impossibly fast and the speed rule cannot see
    it. Only latitude and longitude change: the reported speed and heading come
    from the drone's flight controller, not GPS, so they stay true. The gap
    between the two is what a model can learn to notice.
    """
    if start is None:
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
