import httpx
from fastapi.testclient import TestClient

# API coverage: validate health, controls, streaming prerequisites, and error responses.

from app.main import app, normalize_router_routes


client = TestClient(app)
# Keep each test independent by resetting the shared simulation before control assertions.


def mock_mapping_service(monkeypatch, handler):
    transport = httpx.MockTransport(handler)
    original_client = httpx.AsyncClient
    monkeypatch.setattr(
        "app.main.httpx.AsyncClient",
        lambda **kwargs: original_client(transport=transport, **kwargs),
    )


def test_routing_config_reports_local_service_readiness(monkeypatch):
    monkeypatch.setattr("app.main.GEOCODER_URL", "http://geocoder.internal")
    monkeypatch.setattr("app.main.ROUTER_URL", "http://router.internal")
    monkeypatch.setattr("app.main.ROUTER_TRAFFIC_AWARE", False)

    response = client.get("/api/routing/config")

    assert response.status_code == 200
    assert response.json() == {
        "geocoder_configured": True,
        "router_configured": True,
        "traffic_aware": False,
    }


def test_location_search_explains_when_private_geocoder_is_missing(monkeypatch):
    monkeypatch.setattr("app.main.GEOCODER_URL", "")

    response = client.get("/api/locations/search", params={"q": "Central station"})

    assert response.status_code == 503
    assert "GEOCODER_URL" in response.json()["detail"]


def test_location_search_uses_only_the_configured_geocoder(monkeypatch):
    monkeypatch.setattr("app.main.GEOCODER_URL", "http://geocoder.internal")

    def geocoder_response(request):
        assert request.url.host == "geocoder.internal"
        assert request.url.path == "/search"
        return httpx.Response(
            200,
            json=[{
                "display_name": "Central Station",
                "lat": "40.7000",
                "lon": "-74.0000",
                "type": "station",
            }],
        )

    mock_mapping_service(monkeypatch, geocoder_response)
    response = client.get("/api/locations/search", params={"q": "Central Station"})

    assert response.status_code == 200
    assert response.json()["locations"] == [{
        "label": "Central Station",
        "latitude": 40.7,
        "longitude": -74.0,
        "category": "station",
    }]


def test_route_endpoint_explains_when_private_router_is_missing(monkeypatch):
    monkeypatch.setattr("app.main.ROUTER_URL", "")

    response = client.get(
        "/api/routing/route",
        params={
            "origin_lat": 40.7,
            "origin_lon": -74.0,
            "destination_lat": 40.8,
            "destination_lon": -73.9,
        },
    )

    assert response.status_code == 503
    assert "ROUTER_URL" in response.json()["detail"]


def test_route_endpoint_uses_router_alternatives_and_reports_traffic_mode(monkeypatch):
    monkeypatch.setattr("app.main.ROUTER_URL", "http://router.internal")
    monkeypatch.setattr("app.main.ROUTER_TRAFFIC_AWARE", True)

    def router_response(request):
        assert request.url.host == "router.internal"
        assert request.url.path == "/route/v1/driving/-74.0,40.7;-73.9,40.8"
        return httpx.Response(
            200,
            json={
                "code": "Ok",
                "routes": [
                    {
                        "distance": 900,
                        "duration": 600,
                        "geometry": {"coordinates": [[-74.0, 40.7], [-73.9, 40.8]]},
                    },
                    {
                        "distance": 1200,
                        "duration": 420,
                        "geometry": {"coordinates": [[-74.0, 40.7], [-73.9, 40.8]]},
                    },
                ],
            },
        )

    mock_mapping_service(monkeypatch, router_response)
    response = client.get(
        "/api/routing/route",
        params={
            "origin_lat": 40.7,
            "origin_lon": -74.0,
            "destination_lat": 40.8,
            "destination_lon": -73.9,
        },
    )

    assert response.status_code == 200
    result = response.json()
    assert result["traffic_aware"] is True
    assert result["selected_route_index"] == 0
    assert result["routes"][0]["duration_s"] == 420


def test_router_alternatives_are_ordered_by_estimated_travel_time():
    payload = {
        "code": "Ok",
        "routes": [
            {
                "distance": 900,
                "duration": 600,
                "geometry": {"coordinates": [[-74.0, 40.7], [-73.9, 40.8]]},
            },
            {
                "distance": 1200,
                "duration": 420,
                "geometry": {"coordinates": [[-74.0, 40.7], [-73.9, 40.8]]},
            },
        ],
    }

    routes = normalize_router_routes(payload)

    assert routes[0]["distance_m"] == 1200
    assert routes[0]["duration_s"] == 420


def test_health_endpoint():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_simulation_config_lists_available_vehicle_categories():
    response = client.get("/api/simulation/config")

    assert response.status_code == 200
    config = response.json()
    assert config["vehicle_types"] == ["car", "bus", "truck", "taxi"]
    assert config["vehicle_count"] == 24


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


def test_control_all_intersections():
    response = client.post("/api/simulation/control/all", params={"phase": 2})

    assert response.status_code == 200
    payload = response.json()
    assert payload["changed"] is True
    assert payload["phase"] == 2
    assert payload["intersection_count"] == 9
    assert all(
        intersection["phase"] == 2
        for intersection in payload["simulation"]["intersections"]
    )


def test_simulation_summary_reports_fleet_and_carbon():
    response = client.get("/api/simulation/summary")

    assert response.status_code == 200
    payload = response.json()
    assert payload["fleet"]["total"] == 24
    assert sum(payload["fleet"]["by_type"].values()) == 24
    assert payload["carbon"]["highest_intensity"] >= 0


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
