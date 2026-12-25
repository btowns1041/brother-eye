"""The link graph: objects as nodes, and the ontology's links between them.

Nothing here knows about particular tables. Each step follows whatever links
the ontology lists, so a new link type appears in the graph by itself.
"""

from datetime import datetime

import psycopg
from psycopg import sql

from backend.incident import fetch_object, load_incident
from ontology.loader import LinkType, Ontology

# One flight has hundreds of these, which would bury everything else.
TOO_MANY = {"Position", "TelemetryMessage"}
LIMIT = 25  # neighbours for each link, so one busy node cannot flood the page


def node(ontology: Ontology, type_name: str, item: dict) -> dict:
    object_type = ontology.active_objects[type_name]
    title = str(item[object_type.title_property])
    if type_name in ("Flight", "Alert"):
        title = f"{object_type.label} {item['id']}"
    return {
        "id": f"{type_name}:{item[object_type.primary_key]}",
        "type": type_name,
        "key": item[object_type.primary_key],
        "title": title,
        "properties": item,
    }


def edge(name: str, label: str, source: str, target: str) -> dict:
    return {"id": f"{source}>{name}>{target}", "type": name, "label": label,
            "source": source, "target": target}


def linked_rows(conn, link: LinkType, key, outgoing: bool) -> list[tuple]:
    """Return (key at the other end, decision or None) for one link."""
    if link.link_table:
        table, near, far = (
            link.link_table.table, link.link_table.from_column, link.link_table.to_column,
        )
        if not outgoing:
            near, far = far, near
        extra = sql.Identifier("decision") if "decision" in link.properties else sql.SQL("NULL")
    else:
        # A foreign key sits on the "to" side and holds the "from" side's id.
        table = link.foreign_key.table
        near, far = (link.foreign_key.column, "id") if outgoing else ("id", link.foreign_key.column)
        extra = sql.SQL("NULL")
    query = sql.SQL(
        "SELECT {far}, {extra} FROM {table} WHERE {near} = %s ORDER BY id DESC LIMIT %s"
    )
    return conn.execute(
        query.format(far=sql.Identifier(far), extra=extra, table=sql.Identifier(table),
                     near=sql.Identifier(near)),
        (key, LIMIT),
    ).fetchall()


def expand(conn: psycopg.Connection, ontology: Ontology, type_name: str, key: int) -> dict | None:
    """One object, everything linked to it, and the links. None if it is missing."""
    item = fetch_object(conn, ontology, type_name, key)
    if item is None:
        return None
    centre = node(ontology, type_name, item)
    nodes, edges = {centre["id"]: centre}, {}

    def add(name, label, other_type, other_key, outgoing):
        other = fetch_object(conn, ontology, other_type, other_key)
        if other is None:
            return
        other_node = node(ontology, other_type, other)
        nodes[other_node["id"]] = other_node
        ends = (centre["id"], other_node["id"])
        item = edge(name, label, *(ends if outgoing else reversed(ends)))
        edges[item["id"]] = item

    for name, link in ontology.active_links.items():
        for outgoing in (True, False):
            here, there = link.from_object, link.to_object
            if not outgoing:
                here, there = there, here
            if here != type_name or there in TOO_MANY or link.computed:
                continue
            for other_key, decision in linked_rows(conn, link, key, outgoing):
                # Show "approved" or "rejected" rather than just "decided".
                add(name, decision or link.label, there, other_key, outgoing)

    if type_name == "Alert":
        # The one computed link: other drones close by, worked out as for the
        # incident page, so the two always agree.
        for other in load_incident(conn, ontology, key)["nearby"][:LIMIT]:
            hit = "affected nearby" if other["alert_ids"] else "was nearby"
            add("affected_nearby", hit, "Drone", other["drone"]["id"], True)
    return {"nodes": list(nodes.values()), "edges": list(edges.values())}


def recent_alerts(
    conn: psycopg.Connection, ontology: Ontology, since: datetime | None, until: datetime | None
) -> dict:
    """The starting picture: alerts in a stretch of time with their flights and drones."""
    rows = conn.execute(
        "SELECT a.id, a.flight_id, f.drone_id FROM alerts a JOIN flights f ON f.id = a.flight_id"
        " WHERE (%s::timestamptz IS NULL OR a.window_end >= %s)"
        " AND (%s::timestamptz IS NULL OR a.window_start <= %s)"
        " ORDER BY a.score DESC LIMIT 60",
        (since, since, until, until),
    ).fetchall()
    links = ontology.active_links
    nodes, edges = {}, {}

    def add_node(type_name, key):
        name = f"{type_name}:{key}"
        if name not in nodes:
            nodes[name] = node(ontology, type_name, fetch_object(conn, ontology, type_name, key))
        return name

    for alert_id, flight_id, drone_id in rows:
        alert, flight, drone = (
            add_node("Alert", alert_id), add_node("Flight", flight_id), add_node("Drone", drone_id),
        )
        for item in (
            edge("triggered", links["triggered"].label, flight, alert),
            edge("flew", links["flew"].label, drone, flight),
        ):
            edges[item["id"]] = item
    for alert_id, user_id, decision in conn.execute(
        "SELECT alert_id, user_id, decision FROM decisions WHERE alert_id = ANY(%s)",
        ([row[0] for row in rows],),
    ):
        item = edge("decided", decision, add_node("Operator", user_id), f"Alert:{alert_id}")
        edges[item["id"]] = item
    return {"nodes": list(nodes.values()), "edges": list(edges.values())}
