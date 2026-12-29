"""The agent's four tools, and where they get their facts.

Three tools only read. The fourth, propose_action, only writes down a
suggestion. There is no tool that decides an alert or commands a drone, so
nothing the model says, or is tricked into saying, can do either.
"""

from datetime import timedelta
from typing import Protocol

from detector.command_rules import TRUSTED_SOURCES, safe_command, safe_name

ACTIONS = {
    "ignore_gps": "the drone's GPS is being faked",
    "switch_radio_link": "the radio link is being jammed",
    "block_command_source": "commands came from an unknown source",
    "verify_with_operator": "a trusted source sent commands that break procedure",
    "no_action": "the evidence points to a false alarm",
}


def tool(name, description, properties):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": list(properties),
            },
        },
    }


TOOLS = [
    tool(
        "look_up_drone",
        "Get a drone's model, top speed and how often it has flown.",
        {"callsign": {"type": "string", "description": "for example SIM-04"}},
    ),
    tool(
        "fetch_past_alerts",
        "Get this drone's other alerts and what operators decided about them.",
        {"callsign": {"type": "string"}},
    ),
    tool(
        "fetch_evidence",
        "Get what was measured around an alert: radio link health, commands received, "
        "and other alerts on the same flight at the same time.",
        {"alert_id": {"type": "integer"}},
    ),
    tool(
        "propose_action",
        "Suggest one action to the human operator. Call it once for each separate problem.",
        {
            "action": {"type": "string", "enum": list(ACTIONS)},
            "reason": {"type": "string", "description": "one or two sentences citing evidence"},
        },
    ),
]


class Store(Protocol):
    """Where the reading tools get their facts: the database, or a test scenario."""

    def look_up_drone(self, callsign: str) -> dict: ...
    def fetch_past_alerts(self, callsign: str) -> list[dict]: ...
    def fetch_evidence(self, alert_id: int) -> dict: ...


class DatabaseStore:
    """Answers about one alert only: the agent cannot browse other flights."""

    def __init__(self, conn, alert_id: int):
        self.conn = conn
        self.alert_id = alert_id
        row = conn.execute(
            "SELECT a.flight_id, a.window_start, a.window_end, d.id, d.callsign"
            " FROM alerts a JOIN flights f ON f.id = a.flight_id"
            " JOIN drones d ON d.id = f.drone_id WHERE a.id = %s",
            (alert_id,),
        ).fetchone()
        self.flight_id, self.start, self.end, self.drone_id, self.callsign = row

    def look_up_drone(self, callsign):
        if callsign != self.callsign:
            return {"error": f"This alert is about {self.callsign}, not {callsign}."}
        row = self.conn.execute(
            "SELECT d.model, d.max_speed_mps, count(f.id) FROM drones d"
            " LEFT JOIN flights f ON f.drone_id = d.id WHERE d.id = %s GROUP BY d.id",
            (self.drone_id,),
        ).fetchone()
        return {
            "callsign": callsign, "model": row[0], "max_speed_mps": row[1], "flights": row[2],
        }

    def fetch_past_alerts(self, callsign):
        if callsign != self.callsign:
            return {"error": f"This alert is about {self.callsign}, not {callsign}."}
        rows = self.conn.execute(
            "SELECT a.alert_type, a.score, a.status, a.reason FROM alerts a"
            " JOIN flights f ON f.id = a.flight_id"
            " WHERE f.drone_id = %s AND a.id <> %s ORDER BY a.id DESC LIMIT 10",
            (self.drone_id, self.alert_id),
        ).fetchall()
        return [dict(zip(["alert_type", "score", "status", "reason"], row)) for row in rows]

    def fetch_evidence(self, alert_id):
        if alert_id != self.alert_id:
            return {"error": f"You may only read alert {self.alert_id}."}
        around = (
            self.flight_id,
            self.start - timedelta(seconds=30),
            self.end + timedelta(seconds=30),
        )
        messages = self.conn.execute(
            "SELECT sequence_number, sent_at, received_at FROM telemetry_messages"
            " WHERE flight_id = %s AND sent_at BETWEEN %s AND %s ORDER BY sequence_number",
            around,
        ).fetchall()
        commands = self.conn.execute(
            "SELECT command_type, source FROM commands"
            " WHERE flight_id = %s AND issued_at BETWEEN %s AND %s ORDER BY issued_at, id",
            around,
        ).fetchall()
        others = self.conn.execute(
            "SELECT alert_type, reason FROM alerts WHERE flight_id = %s AND id <> %s"
            " AND window_start <= %s AND window_end >= %s ORDER BY score DESC LIMIT 5",
            (self.flight_id, alert_id, self.end, self.start),
        ).fetchall()
        return {
            "radio_link": link_summary(messages),
            "commands": [describe_command(c, s) for c, s in commands],
            "other_alerts_at_the_same_time": [{"alert_type": t, "reason": r} for t, r in others],
        }


def describe_command(command: str, source: str) -> dict:
    """Say whether the sender is known. The model must not judge that by the name:
    in testing it trusted "ground-station-2", which only looks familiar."""
    return {
        "command": safe_command(command),
        "source": safe_name(source),
        "source_is_known": source in TRUSTED_SOURCES,
    }


def link_summary(messages) -> dict:
    if len(messages) < 2:
        return {"note": "no radio log for this flight"}
    expected = messages[-1][0] - messages[0][0] + 1
    gaps = [(b[1] - a[1]).total_seconds() for a, b in zip(messages, messages[1:])]
    delays = [(received - sent).total_seconds() for _, sent, received in messages]
    return {
        "reports_lost_percent": round(100 * (1 - len(messages) / expected)),
        "longest_silence_s": round(max(gaps)),
        "average_delay_s": round(sum(delays) / len(delays), 2),
        "normal": "about 1 % lost, silences up to 6 s behind hills, 0.13 s delay",
    }
