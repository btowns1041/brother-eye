"""What every check reports, and how nearby trouble spots become one alert."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TypeVar

Item = TypeVar("Item")


@dataclass(frozen=True)
class Finding:
    """A stretch of a flight that looks attacked."""

    window_start: datetime
    window_end: datetime
    score: float
    reason: str
    alert_type: str = "gps_spoofing"
    raised_by: str = "rules"


def group_close(
    items: Iterable[Item], gap: timedelta, span: Callable[[Item], tuple[datetime, datetime]]
) -> list[list[Item]]:
    """Put items in one group while each starts within gap of the group's end.

    Items must be in order of their start. span gives an item's start and end.
    """
    groups: list[list[Item]] = []
    group_end = None
    for item in items:
        start, end = span(item)
        if group_end is not None and start - group_end <= gap:
            groups[-1].append(item)
            group_end = max(group_end, end)
        else:
            groups.append([item])
            group_end = end
    return groups
