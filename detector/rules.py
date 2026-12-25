"""The GPS rule: find positions that no drone could have reached in time.

This file only does math. It never touches the database, and it never sees
which positions were really attacked.
"""

from dataclasses import dataclass
from datetime import datetime

from detector.geo import haversine_m, step_distances

# GPS error alone can make a drone look about 10 % faster than it is, so allow
# a margin before calling a speed impossible.
SPEED_MARGIN = 1.5
# Jumps this close together belong to the same alert. A faked section usually
# shows two: one jump away from the real track and one jump back.
MERGE_SECONDS = 120


@dataclass(frozen=True)
class Report:
    """The parts of a stored position that the rule needs."""

    recorded_at: datetime
    latitude: float
    longitude: float


@dataclass(frozen=True)
class Finding:
    """A stretch of a flight that looks spoofed."""

    window_start: datetime
    window_end: datetime
    score: float
    reason: str
    alert_type: str = "gps_spoofing"
    raised_by: str = "rules"


@dataclass(frozen=True)
class Jump:
    start: datetime
    end: datetime
    meters: float
    speed_mps: float


def distance_m(a: Report, b: Report) -> float:
    return haversine_m(a.latitude, a.longitude, b.latitude, b.longitude)


def find_jumps(reports: list[Report], max_speed_mps: float) -> list[Jump]:
    """Return each step between two reports that was impossibly fast."""
    limit = max_speed_mps * SPEED_MARGIN
    jumps = []
    distances = step_distances([r.latitude for r in reports], [r.longitude for r in reports])
    for a, b, meters in zip(reports, reports[1:], distances):
        seconds = (b.recorded_at - a.recorded_at).total_seconds()
        if seconds <= 0:
            continue  # a repeated report says nothing about speed
        if meters / seconds > limit:
            jumps.append(Jump(a.recorded_at, b.recorded_at, float(meters), float(meters / seconds)))
    return jumps


def check_flight(reports: list[Report], max_speed_mps: float) -> list[Finding]:
    """Group a flight's impossible jumps into findings, worst first."""
    groups: list[list[Jump]] = []
    for jump in find_jumps(reports, max_speed_mps):
        if groups and (jump.start - groups[-1][-1].end).total_seconds() <= MERGE_SECONDS:
            groups[-1].append(jump)
        else:
            groups.append([jump])

    findings = []
    for group in groups:
        worst = max(group, key=lambda jump: jump.speed_mps)
        seconds = (worst.end - worst.start).total_seconds()
        reason = (
            f"Position jumped {worst.meters:.0f} m in {seconds:.0f} s "
            f"({worst.speed_mps:.0f} m/s). This drone's top speed is "
            f"{max_speed_mps:.0f} m/s."
        )
        if len(group) > 1:
            reason += f" {len(group)} impossible jumps in this window."
        findings.append(
            Finding(
                window_start=group[0].start,
                window_end=group[-1].end,
                # How many times faster than possible. Higher is worse.
                score=round(worst.speed_mps / max_speed_mps, 2),
                reason=reason,
            )
        )
    return sorted(findings, key=lambda finding: finding.score, reverse=True)
