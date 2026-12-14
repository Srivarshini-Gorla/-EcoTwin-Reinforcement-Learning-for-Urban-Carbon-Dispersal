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
