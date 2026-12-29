"""The command rule: who sent it, and does it follow the procedure?"""

import re
from datetime import timedelta

from detector.data import Command
from detector.findings import Finding, group_close

TRUSTED_SOURCES = {"ground_station", "mission_planner"}
# Which commands may come straight after which. None means "first of the flight".
ALLOWED_NEXT = {
    None: {"arm"},
    "arm": {"takeoff", "disarm"},
    "takeoff": {"set_waypoint", "pause_mission"},
    "set_waypoint": {"set_waypoint", "pause_mission"},
    "pause_mission": {"resume_mission", "return_to_home"},
    "resume_mission": {"set_waypoint", "pause_mission"},
    "return_to_home": {"land", "pause_mission"},
    "land": {"disarm"},
    "disarm": {"arm"},
}
MERGE = timedelta(seconds=30)
# Commands have no "how far over the limit", so these scores are fixed. A
# stranger is more certain than a broken procedure, which can be an emergency.
UNKNOWN_SOURCE_SCORE = 10.0
ODD_ORDER_SCORE = 5.0


def safe_name(source: str) -> str:
    """A sender chooses its own name, so it may hold a message meant to trick a
    person or the AI agent. Only pass on what looks like a plain name."""
    if re.fullmatch(r"[A-Za-z0-9_-]{1,32}", source):
        return source
    return "(hidden: not a normal sender name)"


def safe_command(command_type: str) -> str:
    """An attacker writes this field too. We know every real command, so anything
    else is hidden rather than passed on."""
    return command_type if command_type in ALLOWED_NEXT else "(hidden: not a known command)"


def odd_commands(commands: list[Command]) -> list[tuple[Command, float, str]]:
    """Return (command, score, why) for each command that breaks a rule."""
    found = []
    previous = None
    for command in commands:
        name = safe_command(command.command_type)
        if command.source not in TRUSTED_SOURCES:
            why = f"{name} came from an unknown source, {safe_name(command.source)}"
            found.append((command, UNKNOWN_SOURCE_SCORE, why))
        elif command.command_type not in ALLOWED_NEXT.get(previous, set()):
            before = safe_command(previous) if previous else "nothing"
            why = f"{name} straight after {before} breaks procedure"
            found.append((command, ODD_ORDER_SCORE, why))
        previous = command.command_type
    return found


def check_commands(commands: list[Command]) -> list[Finding]:
    groups = group_close(
        odd_commands(commands), MERGE, lambda item: (item[0].issued_at, item[0].issued_at)
    )
    findings = [
        Finding(
            window_start=group[0][0].issued_at,
            window_end=group[-1][0].issued_at,
            score=max(score for _, score, _ in group),
            reason=". ".join(why for _, _, why in group) + ".",
            alert_type="command_attack",
        )
        for group in groups
    ]
    return sorted(findings, key=lambda finding: finding.score, reverse=True)
