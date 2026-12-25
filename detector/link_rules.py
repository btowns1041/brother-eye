"""The jamming rule: too many lost reports, a long silence, or a slow link."""

from datetime import datetime, timedelta

from detector.data import Message
from detector.rules import Finding

# Hills and buildings can hide a drone for a few seconds, so wait longer.
GAP_LIMIT_S = 8
# Normal loss is about 1 %. Look at 20 seconds at a time.
LOSS_WINDOW = 20
LOSS_LIMIT = 0.3
DELAY_WINDOW = 10
DELAY_LIMIT_S = 0.6
# Trouble spots this close together are one alert.
MERGE = timedelta(seconds=30)


def link_troubles(messages: list[Message]) -> list[tuple[datetime, datetime, float, str]]:
    """Return (start, end, severity, reason) for each spot over a limit.

    Severity is how many times over the limit it went.
    """
    troubles = []
    for a, b in zip(messages, messages[1:]):
        gap = (b.sent_at - a.sent_at).total_seconds()
        if gap >= GAP_LIMIT_S:
            text = f"No reports for {gap:.0f} s"
            troubles.append((a.sent_at, b.sent_at, gap / GAP_LIMIT_S, text))

    for index, last in enumerate(messages):
        # The messages received among the last LOSS_WINDOW that were sent.
        first = index
        oldest = last.sequence_number - LOSS_WINDOW
        while first > 0 and messages[first - 1].sequence_number > oldest:
            first -= 1
        if last.sequence_number - messages[0].sequence_number >= LOSS_WINDOW:
            loss = 1 - (index - first + 1) / LOSS_WINDOW
            if loss >= LOSS_LIMIT:
                start = last.sent_at - timedelta(seconds=LOSS_WINDOW)
                text = f"{loss:.0%} of reports lost in {LOSS_WINDOW} s"
                troubles.append((start, last.sent_at, loss / LOSS_LIMIT, text))

        recent = messages[max(0, index - DELAY_WINDOW + 1) : index + 1]
        delay = sum((m.received_at - m.sent_at).total_seconds() for m in recent) / len(recent)
        if delay >= DELAY_LIMIT_S:
            text = f"Reports arrived {delay:.1f} s late on average"
            troubles.append((recent[0].sent_at, last.sent_at, delay / DELAY_LIMIT_S, text))
    return sorted(troubles, key=lambda trouble: trouble[0])


def check_link(messages: list[Message]) -> list[Finding]:
    """Group a flight's link troubles into findings, worst first."""
    groups: list[list] = []
    for trouble in link_troubles(messages):
        if groups and trouble[0] - max(t[1] for t in groups[-1]) <= MERGE:
            groups[-1].append(trouble)
        else:
            groups.append([trouble])

    findings = []
    for group in groups:
        # Say the worst thing of each kind: silence, loss, delay.
        worst: dict[str, tuple] = {}
        for trouble in group:
            kind = trouble[3].split()[0] if "lost" not in trouble[3] else "lost"
            if kind not in worst or trouble[2] > worst[kind][2]:
                worst[kind] = trouble
        ranked = sorted(worst.values(), key=lambda t: t[2], reverse=True)
        findings.append(
            Finding(
                window_start=min(t[0] for t in group),
                window_end=max(t[1] for t in group),
                score=round(ranked[0][2], 2),
                reason=". ".join(t[3] for t in ranked) + ".",
                alert_type="jamming",
            )
        )
    return sorted(findings, key=lambda finding: finding.score, reverse=True)
