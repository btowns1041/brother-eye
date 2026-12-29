"""The API server, and the triage screen it serves.

Run from the project root:  uvicorn backend.app:app --reload
Then open http://127.0.0.1:8000

Every route except login needs a signed-in user. Deciding an alert also needs
the operator role. These checks run here on the server, because anyone can
change the code that runs in their own browser.
"""

from datetime import datetime
from pathlib import Path
from typing import Literal

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from psycopg import sql
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from agent.agent import AgentUnavailable, model_name, suggest
from agent.tools import DatabaseStore
from backend.graph import expand, recent_alerts
from backend.incident import load_incident
from backend.security import hash_password, hash_token, new_token, verify_password
from db.connection import connect
from ontology.loader import load_ontology

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
SESSION_HOURS = 8
ONTOLOGY = load_ontology()
# Checked when a username does not exist, so a wrong username takes as long as
# a wrong password and the timing does not reveal which usernames exist.
UNKNOWN_USER_HASH = hash_password("not a real password")

app = FastAPI(title="Brother Eye")
bearer = HTTPBearer(auto_error=False)


class User(BaseModel):
    id: int
    username: str
    display_name: str
    role: Literal["operator", "viewer"]


class LoginRequest(BaseModel):
    username: str
    password: str


class DecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    reason: str | None = Field(default=None, max_length=1000)


def get_db():
    """One database connection per request.

    Autocommit saves each statement straight away, except inside a
    "with conn.transaction():" block, which saves all of it or none of it.
    """
    conn = connect()
    conn.autocommit = True
    try:
        yield conn
    finally:
        conn.close()


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    conn: psycopg.Connection = Depends(get_db),
) -> User:
    """The signed-in user, from the token in the Authorization header."""
    if credentials is None:
        raise HTTPException(401, "Sign in first.")
    row = conn.execute(
        "SELECT u.id, u.username, u.display_name, u.role FROM sessions s"
        " JOIN users u ON u.id = s.user_id"
        " WHERE s.token_hash = %s AND s.expires_at > now()",
        (hash_token(credentials.credentials),),
    ).fetchone()
    if row is None:
        raise HTTPException(401, "Your session has ended. Sign in again.")
    return User(id=row[0], username=row[1], display_name=row[2], role=row[3])


def operator_only(user: User = Depends(current_user)) -> User:
    if user.role != "operator":
        raise HTTPException(403, "Only operators can do this.")
    return user


@app.post("/api/login")
def login(body: LoginRequest, conn: psycopg.Connection = Depends(get_db)):
    row = conn.execute(
        "SELECT id, username, display_name, role, password_hash FROM users"
        " WHERE username = %s",
        (body.username,),
    ).fetchone()
    stored_hash = row[4] if row else UNKNOWN_USER_HASH
    if not verify_password(body.password, stored_hash) or row is None:
        raise HTTPException(401, "Wrong username or password.")

    token = new_token()
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, expires_at)"
        " VALUES (%s, %s, now() + make_interval(hours => %s))",
        (hash_token(token), row[0], SESSION_HOURS),
    )
    user = User(id=row[0], username=row[1], display_name=row[2], role=row[3])
    return {"token": token, "user": user}


@app.post("/api/logout", status_code=204)
def logout(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    conn: psycopg.Connection = Depends(get_db),
):
    if credentials is not None:
        conn.execute(
            "DELETE FROM sessions WHERE token_hash = %s",
            (hash_token(credentials.credentials),),
        )
    return Response(status_code=204)


@app.get("/api/me")
def me(user: User = Depends(current_user)) -> User:
    return user


@app.get("/api/ontology")
def ontology(user: User = Depends(current_user)):
    """The active object and link types, for the screen to label things with."""
    return {
        "object_types": {
            name: item.model_dump() for name, item in ONTOLOGY.active_objects.items()
        },
        "link_types": {
            name: item.model_dump(by_alias=True)
            for name, item in ONTOLOGY.active_links.items()
        },
    }


@app.get("/api/objects/{type_name}")
def list_objects(
    type_name: str,
    request: Request,
    sort: str | None = None,
    descending: bool = False,
    limit: int = Query(default=100, ge=1, le=500),
    user: User = Depends(current_user),
    conn: psycopg.Connection = Depends(get_db),
):
    """List objects of one type, for example /api/objects/Alert?status=pending.

    Any query parameter named after a property filters on it. Table and column
    names come only from the ontology, never from the request, so only the
    properties listed there can be read (never users.password_hash).
    """
    object_type = ONTOLOGY.active_objects.get(type_name)
    if object_type is None:
        raise HTTPException(404, f"Unknown object type '{type_name}'.")
    columns = list(object_type.properties)
    sort = sort or object_type.primary_key
    if sort not in columns:
        raise HTTPException(400, f"Cannot sort by '{sort}'.")
    filters = {k: v for k, v in request.query_params.items() if k in columns}

    query = sql.SQL("SELECT {columns} FROM {table}").format(
        columns=sql.SQL(", ").join(map(sql.Identifier, columns)),
        table=sql.Identifier(object_type.table),
    )
    if filters:
        query += sql.SQL(" WHERE ") + sql.SQL(" AND ").join(
            sql.SQL("{} = %s").format(sql.Identifier(name)) for name in filters
        )
    query += sql.SQL(" ORDER BY {} {} LIMIT %s").format(
        sql.Identifier(sort), sql.SQL("DESC" if descending else "ASC")
    )
    try:
        rows = conn.execute(query, [*filters.values(), limit]).fetchall()
    except psycopg.DataError as error:
        raise HTTPException(400, f"Bad filter value: {error}") from error
    return [dict(zip(columns, row)) for row in rows]


@app.get("/api/alerts/{alert_id}/incident")
def incident(
    alert_id: int,
    user: User = Depends(current_user),
    conn: psycopg.Connection = Depends(get_db),
):
    """The alert, its flight's track and the drones near it, for the incident page.

    Viewers may look too: nothing here changes anything.
    """
    result = load_incident(conn, ONTOLOGY, alert_id)
    if result is None:
        raise HTTPException(404, "No such alert.")
    # The same facts the AI agent sees, so an operator can check its reasoning.
    result["evidence"] = DatabaseStore(conn, alert_id).fetch_evidence(alert_id)
    return result


def lock_pending_alert(conn: psycopg.Connection, alert_id: int) -> None:
    """Stop anyone else changing this alert until the transaction ends.

    Refuses an alert that is missing or already decided. Call it inside a
    transaction, before saving anything about the alert.
    """
    row = conn.execute(
        "SELECT status FROM alerts WHERE id = %s FOR UPDATE", (alert_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, "No such alert.")
    if row[0] != "pending":
        raise HTTPException(409, f"This alert was already {row[0]}.")


@app.post("/api/alerts/{alert_id}/decision")
def decide(
    alert_id: int,
    body: DecisionRequest,
    user: User = Depends(operator_only),
    conn: psycopg.Connection = Depends(get_db),
):
    """Approve or reject an alert's suggestion.

    The decision, the alert's new status and the audit entry are saved
    together, so none of them can exist without the others. Approving only
    records the decision. Nothing is carried out automatically.
    """
    with conn.transaction():
        lock_pending_alert(conn, alert_id)
        conn.execute(
            "INSERT INTO decisions (alert_id, user_id, decision, reason)"
            " VALUES (%s, %s, %s, %s)",
            (alert_id, user.id, body.decision, body.reason),
        )
        conn.execute(
            "UPDATE alerts SET status = %s WHERE id = %s", (body.decision, alert_id)
        )
        conn.execute(
            "INSERT INTO audit_log (user_id, action, alert_id, details)"
            " VALUES (%s, %s, %s, %s)",
            (user.id, f"alert.{body.decision}", alert_id, Jsonb({"reason": body.reason})),
        )
    return {"alert_id": alert_id, "decision": body.decision}


@app.post("/api/alerts/{alert_id}/suggest")
def ask_agent(
    alert_id: int,
    user: User = Depends(operator_only),
    conn: psycopg.Connection = Depends(get_db),
):
    """Ask the AI agent about an alert, and save what it suggests.

    Its suggestions go in the proposals table and the audit log. The alert's
    status does not change: that still takes an operator's decision.
    """
    row = conn.execute(
        "SELECT a.id, d.callsign, a.alert_type, a.score, a.reason, a.raised_by, a.status"
        " FROM alerts a JOIN flights f ON f.id = a.flight_id"
        " JOIN drones d ON d.id = f.drone_id WHERE a.id = %s",
        (alert_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "No such alert.")
    if row[6] != "pending":
        raise HTTPException(409, f"This alert was already {row[6]}.")
    keys = ["alert_id", "drone", "alert_type", "score", "reason", "raised_by"]
    try:
        result = suggest(dict(zip(keys, row)), DatabaseStore(conn, alert_id))
    except AgentUnavailable as error:
        raise HTTPException(503, str(error)) from error

    with conn.transaction():
        # The model can take a while, so someone may have decided meanwhile.
        lock_pending_alert(conn, alert_id)
        for proposal in result.proposals:
            conn.execute(
                "INSERT INTO proposals (alert_id, action, reason, model) VALUES (%s, %s, %s, %s)",
                (alert_id, proposal["action"], proposal["reason"], model_name()),
            )
        conn.execute(
            "INSERT INTO audit_log (user_id, action, alert_id, details)"
            " VALUES (%s, 'agent.asked', %s, %s)",
            (
                user.id,
                alert_id,
                Jsonb(
                    {
                        "model": model_name(),
                        "tools_used": result.tools_used,
                        "suggested": [proposal["action"] for proposal in result.proposals],
                    }
                ),
            ),
        )
    return {"alert_id": alert_id, "proposals": result.proposals}


@app.get("/api/graph")
def graph(
    since: datetime | None = None,
    until: datetime | None = None,
    user: User = Depends(current_user),
    conn: psycopg.Connection = Depends(get_db),
):
    """Alerts in a stretch of time, with the flights, drones and people behind them."""
    return recent_alerts(conn, ONTOLOGY, since, until)


@app.get("/api/graph/{type_name}/{key}")
def graph_neighbours(
    type_name: str,
    key: int,
    user: User = Depends(current_user),
    conn: psycopg.Connection = Depends(get_db),
):
    """One object and everything linked to it, for click to expand."""
    if type_name not in ONTOLOGY.active_objects:
        raise HTTPException(404, f"Unknown object type '{type_name}'.")
    result = expand(conn, ONTOLOGY, type_name, key)
    if result is None:
        raise HTTPException(404, "No such object.")
    return result


@app.get("/api/audit")
def audit_log(
    limit: int = Query(default=200, ge=1, le=1000),
    user: User = Depends(current_user),
    conn: psycopg.Connection = Depends(get_db),
):
    """Newest entries first. Viewers may read it too."""
    rows = conn.execute(
        "SELECT a.id, a.created_at, a.action, a.alert_id, a.details, u.display_name"
        " FROM audit_log a LEFT JOIN users u ON u.id = a.user_id"
        " ORDER BY a.id DESC LIMIT %s",
        (limit,),
    ).fetchall()
    keys = ["id", "created_at", "action", "alert_id", "details", "user"]
    return [dict(zip(keys, row)) for row in rows]


# Last, so the /api routes above take priority over files.
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
