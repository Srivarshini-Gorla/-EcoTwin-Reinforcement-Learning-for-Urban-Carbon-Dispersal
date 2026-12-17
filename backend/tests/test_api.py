from fastapi.testclient import TestClient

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
