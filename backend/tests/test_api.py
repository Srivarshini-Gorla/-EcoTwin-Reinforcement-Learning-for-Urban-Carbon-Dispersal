from fastapi.testclient import TestClient

# API coverage: validate health, controls, streaming prerequisites, and error responses.

from app.main import app


client = TestClient(app)


def test_health_endpoint():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_reset_and_step_simulation():
    reset = client.post("/api/simulation/reset")
    assert reset.status_code == 200
    assert reset.json()["simulation"]["step"] == 0

    stepped = client.post("/api/simulation/step?action=1")
    assert stepped.status_code == 200
    payload = stepped.json()
    assert payload["simulation"]["step"] == 1
    assert len(payload["simulation"]["vehicles"]) == 24


def test_step_rejects_actions_outside_the_action_space():
    response = client.post("/api/simulation/step?action=36")

    assert response.status_code == 422
    assert "action must be between" in response.json()["detail"]


def test_control_rejects_invalid_phase():
    response = client.post(
        "/api/simulation/control",
        params={"intersection_id": "i-0-0", "phase": 4},
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "phase must be between 0 and 3"


def test_control_rejects_unknown_intersection():
    response = client.post(
        "/api/simulation/control",
        params={"intersection_id": "missing", "phase": 1},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "intersection not found"


def test_pause_resume_and_status():
    client.post("/api/simulation/reset")
    paused = client.post("/api/simulation/pause")
    assert paused.status_code == 200
    assert paused.json()["running"] is False

    status = client.get("/api/simulation/status")
    assert status.status_code == 200
    assert status.json()["current_state"]["running"] is False

    paused_step = client.post("/api/simulation/step?action=0")
    assert paused_step.status_code == 200
    assert paused_step.json()["running"] is False

    resumed = client.post("/api/simulation/resume")
    assert resumed.status_code == 200
    assert resumed.json()["running"] is True

    status = client.get("/api/simulation/status")
    assert status.status_code == 200
    assert status.json()["running"] is True
