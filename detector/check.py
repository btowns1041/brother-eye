"""Check one flight with every rule and, if there is one, the model."""

from detector.command_rules import check_commands
from detector.data import FlightData
from detector.findings import Finding
from detector.link_rules import check_link
from detector.model import Model, check_flight_model
from detector.rules import check_flight


def check_rules(flight: FlightData) -> list[Finding]:
    return (
        check_flight(flight.reports, flight.max_speed_mps)
        + check_link(flight.messages)
        + check_commands(flight.commands)
    )


def same_problem(a: Finding, b: Finding) -> bool:
    """The same type at the same time. Two types at once are two problems."""
    return (
        a.alert_type == b.alert_type
        and a.window_start <= b.window_end
        and b.window_start <= a.window_end
    )


def merge(rules: list[Finding], model: list[Finding]) -> list[Finding]:
    """Everything the rules found, plus what only the model noticed.

    A rule can say exactly what broke, so when both point at the same moment
    the operator sees the rule's alert and not a second, vaguer one.
    """
    extra = [m for m in model if not any(same_problem(m, r) for r in rules)]
    return sorted(rules + extra, key=lambda finding: finding.score, reverse=True)


def check_all(flight: FlightData, model: Model | None) -> list[Finding]:
    """Without a model, only the rules are used."""
    return merge(check_rules(flight), check_flight_model(flight, model) if model else [])
