import pytest
from fastapi.testclient import TestClient

from backend.app import ONTOLOGY, app, get_db
from backend.security import hash_password
from backend.set_password import set_password
from detector.run import detect
from simulator.run import simulate

PASSWORD = "test-password-1"


@pytest.fixture
def client(db):
    """An API client that uses the test tables, with an operator, a viewer and alerts."""
    for username, role in [("olive", "operator"), ("victor", "viewer")]:
        db.execute(
            "INSERT INTO users (username, display_name, password_hash, role)"
            " VALUES (%s, %s, %s, %s)",
            (username, username.title(), hash_password(PASSWORD), role),
        )
    simulate(db, flights=6, attacks=3, seed=1)
    detect(db)

    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def sign_in(client, username):
    response = client.post("/api/login", json={"username": username, "password": PASSWORD})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


def pending_alert_id(client, headers):
    alerts = client.get("/api/objects/Alert?status=pending", headers=headers).json()
    return alerts[0]["id"]


def test_wrong_password_or_username_is_refused(client):
    for username, password in [("olive", "wrong"), ("nobody", PASSWORD)]:
        response = client.post("/api/login", json={"username": username, "password": password})
        assert response.status_code == 401


def test_api_needs_sign_in(client):
    assert client.get("/api/objects/Alert").status_code == 401
    bad = {"Authorization": "Bearer made-up-token"}
    assert client.get("/api/objects/Alert", headers=bad).status_code == 401


def test_sign_out_ends_the_session(client):
    headers = sign_in(client, "olive")
    assert client.post("/api/logout", headers=headers).status_code == 204
    assert client.get("/api/me", headers=headers).status_code == 401


def test_alerts_come_ranked_by_score(client):
    headers = sign_in(client, "victor")
    alerts = client.get(
        "/api/objects/Alert?status=pending&sort=score&descending=true", headers=headers
    ).json()
    scores = [alert["score"] for alert in alerts]
    assert len(scores) == 3
    assert scores == sorted(scores, reverse=True)


def test_objects_show_only_ontology_properties(client):
    headers = sign_in(client, "victor")
    users = client.get("/api/objects/Operator", headers=headers).json()
    assert len(users) == 2
    for user in users:
        assert set(user) == set(ONTOLOGY.object_types["Operator"].properties)


def test_unknown_or_planned_types_are_refused(client):
    headers = sign_in(client, "olive")
    for name in ["AttackLabel", "attack_labels", "attack_windows"]:
        assert client.get(f"/api/objects/{name}", headers=headers).status_code == 404
    response = client.get("/api/objects/Alert?sort=password_hash", headers=headers)
    assert response.status_code == 400


def test_viewer_cannot_decide(client, db):
    headers = sign_in(client, "victor")
    alert_id = pending_alert_id(client, headers)
    response = client.post(
        f"/api/alerts/{alert_id}/decision", json={"decision": "approved"}, headers=headers
    )
    assert response.status_code == 403
    assert db.execute("SELECT count(*) FROM decisions").fetchone()[0] == 0


def test_operator_decision_is_saved_with_its_audit_entry(client, db):
    headers = sign_in(client, "olive")
    alert_id = pending_alert_id(client, headers)
    response = client.post(
        f"/api/alerts/{alert_id}/decision",
        json={"decision": "rejected", "reason": "Known test flight"},
        headers=headers,
    )
    assert response.status_code == 200

    status = db.execute("SELECT status FROM alerts WHERE id = %s", (alert_id,)).fetchone()
    assert status == ("rejected",)
    newest = client.get("/api/audit", headers=headers).json()[0]
    assert newest["action"] == "alert.rejected"
    assert newest["alert_id"] == alert_id
    assert newest["user"] == "Olive"
    assert newest["details"] == {"reason": "Known test flight"}


def test_alert_cannot_be_decided_twice(client):
    headers = sign_in(client, "olive")
    alert_id = pending_alert_id(client, headers)
    url = f"/api/alerts/{alert_id}/decision"
    assert client.post(url, json={"decision": "approved"}, headers=headers).status_code == 200
    second = client.post(url, json={"decision": "rejected"}, headers=headers)
    assert second.status_code == 409


def test_triage_screen_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Brother Eye" in response.text


def test_changing_a_password_signs_the_user_out(client, db):
    old_headers = sign_in(client, "olive")

    assert set_password(db, "olive", "new-password-2")
    assert not set_password(db, "nobody", "new-password-2")

    assert client.get("/api/me", headers=old_headers).status_code == 401
    old = client.post("/api/login", json={"username": "olive", "password": PASSWORD})
    assert old.status_code == 401
    new = client.post("/api/login", json={"username": "olive", "password": "new-password-2"})
    assert new.status_code == 200
    action = db.execute("SELECT action FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
    assert action == ("user.password_changed",)


def test_viewer_can_open_an_incident(client):
    headers = sign_in(client, "victor")
    alert_id = pending_alert_id(client, headers)
    response = client.get(f"/api/alerts/{alert_id}/incident", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["alert"]["id"] == alert_id
    assert set(body["alert"]) == set(ONTOLOGY.object_types["Alert"].properties)
    assert any(point["in_window"] for point in body["track"])
    flight_id = body["flight"]["id"]
    assert all(item["flight_id"] != flight_id for item in body["nearby"])


def test_incident_needs_sign_in_and_a_real_alert(client):
    assert client.get("/api/alerts/1/incident").status_code == 401
    headers = sign_in(client, "victor")
    assert client.get("/api/alerts/999999/incident", headers=headers).status_code == 404


def test_agent_suggests_but_never_decides(client, db, monkeypatch):
    from agent.agent import Result

    found = Result([{"action": "ignore_gps", "reason": "It jumped."}], ["fetch_evidence"])
    monkeypatch.setattr("backend.app.suggest", lambda alert, store: found)
    viewer, operator = sign_in(client, "victor"), sign_in(client, "olive")
    alert_id = pending_alert_id(client, operator)

    url = f"/api/alerts/{alert_id}/suggest"
    assert client.post(url, headers=viewer).status_code == 403
    assert client.post(url, headers=operator).status_code == 200

    saved = client.get(f"/api/objects/Proposal?alert_id={alert_id}", headers=viewer).json()
    assert [p["action"] for p in saved] == ["ignore_gps"]
    status = db.execute("SELECT status FROM alerts WHERE id = %s", (alert_id,)).fetchone()
    assert status == ("pending",)
    assert db.execute("SELECT count(*) FROM decisions").fetchone() == (0,)
    newest = client.get("/api/audit", headers=viewer).json()[0]
    assert (newest["action"], newest["user"]) == ("agent.asked", "Olive")


def test_a_suggestion_that_arrives_after_the_decision_is_not_saved(client, db, monkeypatch):
    from agent.agent import Result

    operator = sign_in(client, "olive")
    alert_id = pending_alert_id(client, operator)

    def slow_agent(alert, store):
        # Someone decides while the model is still thinking.
        url = f"/api/alerts/{alert_id}/decision"
        client.post(url, json={"decision": "approved"}, headers=operator)
        return Result([{"action": "ignore_gps", "reason": "It jumped."}], ["fetch_evidence"])

    monkeypatch.setattr("backend.app.suggest", slow_agent)
    response = client.post(f"/api/alerts/{alert_id}/suggest", headers=operator)
    assert response.status_code == 409
    assert db.execute("SELECT count(*) FROM proposals").fetchone() == (0,)
    newest = client.get("/api/audit", headers=operator).json()[0]
    assert newest["action"] == "alert.approved"


def test_agent_being_offline_is_a_clear_error(client, monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:9")
    headers = sign_in(client, "olive")
    response = client.post(
        f"/api/alerts/{pending_alert_id(client, headers)}/suggest", headers=headers
    )
    assert response.status_code == 503
    assert "Ollama" in response.json()["detail"]


def test_graph_starts_from_alerts_and_filters_by_time(client):
    assert client.get("/api/graph").status_code == 401
    headers = sign_in(client, "victor")
    graph = client.get("/api/graph", headers=headers).json()
    kinds = [node["type"] for node in graph["nodes"]]
    assert kinds.count("Alert") == 3
    assert {"Drone", "Flight"} <= set(kinds)
    ids = {node["id"] for node in graph["nodes"]}
    assert all(e["source"] in ids and e["target"] in ids for e in graph["edges"])

    empty = client.get("/api/graph?until=2001-01-01T00:00:00Z", headers=headers).json()
    assert empty == {"nodes": [], "edges": []}


def test_graph_expands_an_alert_and_shows_the_decision(client):
    headers = sign_in(client, "olive")
    alert_id = pending_alert_id(client, headers)
    client.post(
        f"/api/alerts/{alert_id}/decision", json={"decision": "approved"}, headers=headers
    )
    graph = client.get(f"/api/graph/Alert/{alert_id}", headers=headers).json()
    labels = {edge["type"]: edge["label"] for edge in graph["edges"]}
    assert labels["triggered"] == "triggered"
    assert labels["decided"] == "approved"
    assert not any("password" in key for n in graph["nodes"] for key in n["properties"])


def test_graph_expands_every_type_and_refuses_unknown_ones(client):
    headers = sign_in(client, "victor")
    for name in ["Drone", "Flight", "Command", "Operator"]:
        key = client.get(f"/api/objects/{name}", headers=headers).json()[0]["id"]
        graph = client.get(f"/api/graph/{name}/{key}", headers=headers).json()
        assert graph["nodes"][0]["id"] == f"{name}:{key}"
        assert not {"Position", "TelemetryMessage"} & {n["type"] for n in graph["nodes"]}
    assert client.get("/api/graph/users/1", headers=headers).status_code == 404
    assert client.get("/api/graph/Drone/999999", headers=headers).status_code == 404
