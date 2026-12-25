"""Turn a flight into numbers that a model can learn from.

One row per report. The model only sees these columns, so each one is a way in
which an attack could look different from normal flying. No label is read here.
"""

import numpy as np

from detector.command_rules import odd_commands
from detector.data import FlightData
from detector.geo import step_distances

SMOOTHING_REPORTS = 10
LINK_WINDOW_S = 20
COMMAND_WINDOW_S = 20
METERS_PER_DEGREE = 111_320

# Name, and the attack it points to when it is the most unusual column.
FEATURES = {
    "gps_speed": "gps_spoofing",  # how fast GPS says it moved: a jump is huge
    "velocity_gap": "gps_spoofing",  # GPS movement minus the drone's own report
    "velocity_gap_avg": "gps_spoofing",  # the same over 10 reports: shows a drift
    "gap_s": "jamming",  # seconds since the last report
    "loss": "jamming",  # share of the last 20 s of reports that never came
    "delay_s": "jamming",  # average delay over the last 10 reports
    "odd_commands": "command_attack",  # odd commands in the last 20 s
}
NAMES = list(FEATURES)


def rolling_mean(values: np.ndarray, width: int) -> np.ndarray:
    """Mean of each value and up to width - 1 values before it."""
    total = np.cumsum(np.insert(values, 0, 0.0))
    ends = np.arange(1, len(values) + 1)
    starts = np.maximum(ends - width, 0)
    return (total[ends] - total[starts]) / (ends - starts)


def flight_features(flight: FlightData) -> tuple[list, np.ndarray]:
    """Return the time of each row and the rows, one column per feature.

    The first report has nothing before it to compare with, so it has no row.
    """
    # A repeated timestamp would mean dividing by zero, so keep one of each.
    reports = []
    for report in flight.reports:
        if not reports or report.recorded_at > reports[-1].recorded_at:
            reports.append(report)
    if len(reports) < 2:
        return [], np.empty((0, len(NAMES)))

    seconds = np.array([r.recorded_at.timestamp() for r in reports])
    lat = np.array([r.latitude for r in reports])
    lon = np.array([r.longitude for r in reports])
    speed = np.array([r.speed_mps for r in reports])
    heading = np.radians([r.heading_deg for r in reports])
    gap_s = np.diff(seconds)

    # Two arrows for each step: how GPS says it moved, and how the drone says
    # it moved. They agree on a normal flight and split when GPS is faked.
    gps_north = np.diff(lat) * METERS_PER_DEGREE / gap_s
    gps_east = np.diff(lon) * METERS_PER_DEGREE * np.cos(np.radians(lat[:-1])) / gap_s
    own_north, own_east = speed * np.cos(heading), speed * np.sin(heading)
    if np.median(gap_s) < 2:
        # Most reports are a second apart: movement matches the later report.
        own_north, own_east = own_north[1:], own_east[1:]
    else:
        own_north = (own_north[1:] + own_north[:-1]) / 2
        own_east = (own_east[1:] + own_east[:-1]) / 2
    # After a gap the drone may have turned unseen, so the arrows cannot be
    # compared. Leave those steps to the jamming columns.
    known = gap_s < 3 * np.median(gap_s)
    split_north = np.where(known, gps_north - own_north, 0)
    split_east = np.where(known, gps_east - own_east, 0)

    # Average the arrows first and measure second. GPS noise points a different
    # way each second and cancels out, but a drift always points the same way.
    drift = np.hypot(
        rolling_mean(split_north, SMOOTHING_REPORTS), rolling_mean(split_east, SMOOTHING_REPORTS)
    )
    # An average of one or two reports is mostly noise, so skip the first few.
    drift[: SMOOTHING_REPORTS // 2] = 0

    rows = np.column_stack(
        [
            step_distances(lat, lon) / gap_s,
            np.hypot(split_north, split_east),
            drift,
            gap_s,
            *link_columns(flight, seconds[1:]),
            command_column(flight, seconds[1:]),
        ]
    )
    return [r.recorded_at for r in reports[1:]], rows


def link_columns(flight: FlightData, seconds: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Lost share and average delay at each moment. Zeros if nothing was logged."""
    if len(flight.messages) < 2:
        return np.zeros(len(seconds)), np.zeros(len(seconds))
    sent = np.array([m.sent_at.timestamp() for m in flight.messages])
    received = np.array([m.received_at.timestamp() for m in flight.messages])
    number = np.array([m.sequence_number for m in flight.messages])
    last = np.clip(np.searchsorted(sent, seconds, side="right") - 1, 0, None)
    first = np.searchsorted(sent, seconds - LINK_WINDOW_S)
    expected = number[last] - number[np.minimum(first, last)] + 1
    # If the window opens inside a gap, count from the last message before it.
    before = np.maximum(first - 1, 0)
    expected = np.maximum(expected, np.minimum(number[last] - number[before], LINK_WINDOW_S))
    loss = 1 - np.minimum((last - first + 1) / np.maximum(expected, 1), 1)
    delay = rolling_mean(received - sent, SMOOTHING_REPORTS)[last]
    return loss, delay


def command_column(flight: FlightData, seconds: np.ndarray) -> np.ndarray:
    """How many odd commands arrived in the last 20 seconds."""
    odd = np.array([c.issued_at.timestamp() for c, _, _ in odd_commands(flight.commands)])
    if len(odd) == 0:
        return np.zeros(len(seconds))
    age = seconds[:, None] - odd[None, :]
    return ((age >= 0) & (age < COMMAND_WINDOW_S)).sum(axis=1)
