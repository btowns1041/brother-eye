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
    for name in ["AttackLabel", "attack_labels", "Command"]:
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
