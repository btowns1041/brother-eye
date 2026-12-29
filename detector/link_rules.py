"""The jamming rule: too many lost reports, a long silence, or a slow link."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from detector.data import Message
from detector.findings import Finding, group_close

# Hills and buildings can hide a drone for a few seconds, so wait longer.
GAP_LIMIT_S = 8
# Normal loss is about 1 %. Look at 20 seconds at a time.
LOSS_WINDOW = 20
LOSS_LIMIT = 0.3
DELAY_WINDOW = 10
DELAY_LIMIT_S = 0.6
# Trouble spots this close together are one alert.
MERGE = timedelta(seconds=30)


@dataclass(frozen=True)
class Trouble:
    kind: str  # "silence", "loss" or "delay"
    start: datetime
    end: datetime
    severity: float  # how many times over the limit it went
    reason: str


def link_troubles(messages: list[Message]) -> list[Trouble]:
    """Return each spot where the link went over a limit, in order of start."""
    troubles = []
    for a, b in zip(messages, messages[1:]):
        gap = (b.sent_at - a.sent_at).total_seconds()
        if gap >= GAP_LIMIT_S:
            text = f"No reports for {gap:.0f} s"
            troubles.append(Trouble("silence", a.sent_at, b.sent_at, gap / GAP_LIMIT_S, text))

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
                troubles.append(Trouble("loss", start, last.sent_at, loss / LOSS_LIMIT, text))

        recent = messages[max(0, index - DELAY_WINDOW + 1) : index + 1]
        delay = sum((m.received_at - m.sent_at).total_seconds() for m in recent) / len(recent)
        if delay >= DELAY_LIMIT_S:
            text = f"Reports arrived {delay:.1f} s late on average"
            severity = delay / DELAY_LIMIT_S
            troubles.append(Trouble("delay", recent[0].sent_at, last.sent_at, severity, text))
    return sorted(troubles, key=lambda trouble: trouble.start)


def check_link(messages: list[Message]) -> list[Finding]:
    """Group a flight's link troubles into findings, worst first."""
    findings = []
    for group in group_close(link_troubles(messages), MERGE, lambda t: (t.start, t.end)):
        # Say the worst thing of each kind: silence, loss, delay.
        worst: dict[str, Trouble] = {}
        for trouble in group:
            if trouble.kind not in worst or trouble.severity > worst[trouble.kind].severity:
                worst[trouble.kind] = trouble
        ranked = sorted(worst.values(), key=lambda t: t.severity, reverse=True)
        findings.append(
            Finding(
                window_start=min(t.start for t in group),
                window_end=max(t.end for t in group),
                score=round(ranked[0].severity, 2),
                reason=". ".join(t.reason for t in ranked) + ".",
                alert_type="jamming",
            )
        )
    return sorted(findings, key=lambda finding: finding.score, reverse=True)
