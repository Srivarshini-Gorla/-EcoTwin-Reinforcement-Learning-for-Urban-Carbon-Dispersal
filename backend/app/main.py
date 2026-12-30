from __future__ import annotations

# API module: exposes REST controls and a reconnectable live simulation stream.
import asyncio
import math
import os
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .rl_environment import EcoTwinEnv
from .simulation import VEHICLE_TYPES


app = FastAPI(
    title="EcoTwin API",
    version="1.3.0",
    description="Real-time urban traffic, carbon, fleet, and reinforcement-learning control API",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173",
        ).split(",")
        if origin.strip()
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

environment = EcoTwinEnv()
running = True
lock = asyncio.Lock()
STREAM_INTERVAL_SECONDS = float(os.getenv("STREAM_INTERVAL_SECONDS", "0.5"))
MAX_STREAM_STEP = int(os.getenv("MAX_STREAM_STEP", "1000"))
# Streaming bounds keep WebSocket traffic predictable under both local and Docker runs.
GEOCODER_URL = os.getenv("GEOCODER_URL", "").strip().rstrip("/")
ROUTER_URL = os.getenv("ROUTER_URL", "").strip().rstrip("/")
ROUTER_TRAFFIC_AWARE = os.getenv("ROUTER_TRAFFIC_AWARE", "").strip().lower() in {
    "1",
    "true",
    "yes",
}


async def fetch_service_json(
    service_name: str,
    url: str,
    params: dict[str, str] | None = None,
) -> Any:
    """Request JSON from a configured self-hosted mapping service."""
    try:
        async with httpx.AsyncClient(
            timeout=10.0,
            headers={"User-Agent": "EcoTwin/1.1 self-hosted-mapping-client"},
        ) as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Configured {service_name} returned HTTP {exc.response.status_code}",
        ) from exc
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Could not reach the configured {service_name}",
        ) from exc
    try:
        return response.json()
    except ValueError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Configured {service_name} returned invalid JSON",
        ) from exc


def normalize_router_routes(payload: Any) -> list[dict]:
    """Validate OSRM-compatible alternatives and order them by estimated travel time."""
    if not isinstance(payload, dict):
        raise HTTPException(status_code=502, detail="Router returned an invalid response")
    if payload.get("code") == "NoRoute":
        raise HTTPException(status_code=404, detail="No route found between these locations")
    raw_routes = payload.get("routes")
    if payload.get("code") != "Ok" or not isinstance(raw_routes, list):
        raise HTTPException(status_code=502, detail="Router did not return valid route alternatives")

    routes = []
    for route in raw_routes[:3]:
        if not isinstance(route, dict):
            raise HTTPException(status_code=502, detail="Router returned a malformed route")
        geometry = route.get("geometry")
        coordinates = geometry.get("coordinates") if isinstance(geometry, dict) else None
        if not isinstance(coordinates, list) or len(coordinates) < 2:
            raise HTTPException(status_code=502, detail="Router route is missing its map geometry")
        try:
            distance_m = float(route["distance"])
            duration_s = float(route["duration"])
            points = [[float(point[0]), float(point[1])] for point in coordinates]
        except (KeyError, TypeError, ValueError, IndexError, OverflowError) as exc:
            raise HTTPException(status_code=502, detail="Router returned invalid route measurements") from exc
        if (
            not math.isfinite(distance_m)
            or not math.isfinite(duration_s)
            or distance_m < 0
            or duration_s < 0
            or any(
                not math.isfinite(lon)
                or not math.isfinite(lat)
                or not -180 <= lon <= 180
                or not -90 <= lat <= 90
                for lon, lat in points
            )
        ):
            raise HTTPException(status_code=502, detail="Router returned out-of-range route data")
        routes.append({
            "distance_m": distance_m,
            "duration_s": duration_s,
            "coordinates": points,
        })
    if not routes:
        raise HTTPException(status_code=404, detail="No route found between these locations")
    return sorted(routes, key=lambda route: route["duration_s"])


def attach_running_state(state: dict, is_running: bool) -> dict:
    """Attach a consistent runtime status without mutating shared snapshots."""
    result = dict(state)
    result["running"] = is_running
    return result


@app.get("/api/health")
async def health():
    async with lock:
        snapshot = environment.simulation.snapshot()
    return {
        "status": "ok",
        "running": running,
        "step": snapshot["step"],
        "max_step": environment.simulation.max_step,
        "stream_interval_seconds": STREAM_INTERVAL_SECONDS,
    }


@app.get("/api/simulation/config")
async def get_simulation_config():
    async with lock:
        snapshot = environment.simulation.snapshot()
    return {
        "action_space": environment.action_space,
        "observation_size": environment.observation_size,
        "grid_size": environment.simulation.grid_size,
        "vehicle_count": environment.simulation.vehicle_count,
        "vehicle_types": list(VEHICLE_TYPES),
        "max_step": environment.simulation.max_step,
        "stream_limit": min(MAX_STREAM_STEP, environment.simulation.max_step),
        "stream_interval_seconds": STREAM_INTERVAL_SECONDS,
        "current_step": snapshot["step"],
    }


@app.get("/api/simulation/summary")
async def get_simulation_summary():
    """Provide a compact dashboard summary for fleet and carbon monitoring."""
    async with lock:
        snapshot = attach_running_state(environment.simulation.snapshot(), running)

    vehicles = snapshot["vehicles"]
    vehicle_counts: dict[str, int] = {}
    for vehicle in vehicles:
        vehicle_type = str(vehicle["type"])
        vehicle_counts[vehicle_type] = vehicle_counts.get(vehicle_type, 0) + 1

    carbon_cells = snapshot["carbon_cells"]
    highest_carbon = max(
        (cell["intensity"] for cell in carbon_cells),
        default=0.0,
    )
    return {
        "step": snapshot["step"],
        "done": snapshot["done"],
        "running": snapshot["running"],
        "metrics": snapshot["metrics"],
        "fleet": {
            "total": len(vehicles),
            "moving": snapshot["metrics"]["active_vehicles"],
            "stopped": snapshot["metrics"]["stopped_vehicles"],
            "by_type": dict(sorted(vehicle_counts.items())),
        },
        "carbon": {
            "highest_intensity": round(highest_carbon, 4),
            "hotspot_count": sum(
                1 for cell in carbon_cells if cell["intensity"] >= 0.6
            ),
        },
    }


@app.get("/api/routing/config")
async def get_routing_config():
    """Report which private map services are configured without exposing their URLs."""
    return {
        "geocoder_configured": bool(GEOCODER_URL),
        "router_configured": bool(ROUTER_URL),
        "traffic_aware": ROUTER_TRAFFIC_AWARE,
    }


@app.get("/api/locations/search")
async def search_locations(q: str = Query(min_length=2, max_length=160)):
    """Search the configured self-hosted Nominatim-compatible geocoder."""
    if not GEOCODER_URL:
        raise HTTPException(
            status_code=503,
            detail="Location search is not configured; set GEOCODER_URL to a self-hosted geocoder.",
        )
    if len(q.strip()) < 2:
        raise HTTPException(status_code=422, detail="Location search must contain at least 2 characters")
    payload = await fetch_service_json(
        "geocoder",
        f"{GEOCODER_URL}/search",
        {"q": q.strip(), "format": "jsonv2", "limit": "5"},
    )
    if not isinstance(payload, list):
        raise HTTPException(status_code=502, detail="Geocoder returned an invalid result list")

    locations = []
    for place in payload:
        if not isinstance(place, dict) or not isinstance(place.get("display_name"), str):
            raise HTTPException(status_code=502, detail="Geocoder returned a malformed location")
        try:
            latitude = float(place["lat"])
            longitude = float(place["lon"])
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise HTTPException(status_code=502, detail="Geocoder returned invalid coordinates") from exc
        if (
            not math.isfinite(latitude)
            or not math.isfinite(longitude)
            or not -90 <= latitude <= 90
            or not -180 <= longitude <= 180
        ):
            raise HTTPException(status_code=502, detail="Geocoder returned out-of-range coordinates")
        locations.append({
            "label": place["display_name"],
            "latitude": latitude,
            "longitude": longitude,
            "category": str(place.get("type") or place.get("class") or "location"),
        })
    return {"locations": locations}


@app.get("/api/routing/route")
async def get_route(
    origin_lat: float = Query(..., ge=-90, le=90),
    origin_lon: float = Query(..., ge=-180, le=180),
    destination_lat: float = Query(..., ge=-90, le=90),
    destination_lon: float = Query(..., ge=-180, le=180),
):
    """Return up to three OSRM-compatible driving routes, fastest estimate first."""
    if not ROUTER_URL:
        raise HTTPException(
            status_code=503,
            detail="Route planning is not configured; set ROUTER_URL to a self-hosted router.",
        )
    coordinates = (
        f"{origin_lon},{origin_lat};"
        f"{destination_lon},{destination_lat}"
    )
    payload = await fetch_service_json(
        "router",
        f"{ROUTER_URL}/route/v1/driving/{coordinates}",
        {"alternatives": "3", "overview": "full", "geometries": "geojson", "steps": "false"},
    )
    return {
        "routes": normalize_router_routes(payload),
        "selected_route_index": 0,
        "traffic_aware": ROUTER_TRAFFIC_AWARE,
    }


@app.post("/api/simulation/reset")
async def reset_simulation():
    global running
    async with lock:
        running = True
        state = environment.reset()
    snapshot = attach_running_state(environment.simulation.snapshot(), True)
    return {"state": state.tolist(), "simulation": snapshot}


@app.post("/api/simulation/step")
async def step_simulation(action: int = 0):
    global running
    if action < 0 or action >= environment.action_space:
        raise HTTPException(
            status_code=422,
            detail=f"action must be between 0 and {environment.action_space - 1}",
        )
    async with lock:
        if not running:
            snapshot = attach_running_state(environment.simulation.snapshot(), False)
            return {"running": False, "simulation": snapshot}
        _, reward, done, state = environment.step(action)
        running = not done
    state = attach_running_state(state, running)
    return {"reward": reward, "done": done, "running": running, "simulation": state}


@app.post("/api/simulation/control")
async def set_control(intersection_id: str, phase: int):
    if phase < 0 or phase > 3:
        raise HTTPException(status_code=422, detail="phase must be between 0 and 3")
    async with lock:
        try:
            changed = environment.simulation.set_phase(intersection_id, phase)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        state = environment.simulation.snapshot()
        if not changed:
            raise HTTPException(status_code=404, detail="intersection not found")
    state["running"] = running
    return {"changed": changed, "simulation": state}


@app.post("/api/simulation/control/all")
async def set_all_controls(phase: int):
    """Set the same phase on every traffic light in the city."""
    if phase < 0 or phase > 3:
        raise HTTPException(status_code=422, detail="phase must be between 0 and 3")
    async with lock:
        environment.simulation.set_all_phases(phase)
        state = attach_running_state(environment.simulation.snapshot(), running)
    return {
        "changed": True,
        "intersection_count": len(environment.simulation.intersections),
        "phase": phase,
        "simulation": state,
    }


@app.post("/api/simulation/pause")
async def pause_simulation():
    global running
    async with lock:
        running = False
        snapshot = environment.simulation.snapshot()
    snapshot["running"] = False
    return {"running": False, "simulation": snapshot}


@app.post("/api/simulation/resume")
async def resume_simulation():
    global running
    async with lock:
        if environment.simulation.step_count >= environment.simulation.max_step:
            state = environment.simulation.reset()
        else:
            state = environment.simulation.snapshot()
        running = True
    state["running"] = True
    return {"running": True, "simulation": state}


@app.get("/api/simulation/state")
async def get_state():
    async with lock:
        state = environment.simulation.snapshot()
    state["running"] = running
    return state


@app.get("/api/simulation/status")
async def get_simulation_status():
    async with lock:
        snapshot = attach_running_state(environment.simulation.snapshot(), running)
        return {"running": running, "current_state": snapshot}


@app.websocket("/ws/simulation")
async def simulation_stream(websocket: WebSocket):
    global running
    await websocket.accept()
    try:
        while True:
            async with lock:
                is_running = running
            if not is_running:
                await asyncio.sleep(STREAM_INTERVAL_SECONDS)
                continue
            async with lock:
                if environment.simulation.step_count >= min(
                    MAX_STREAM_STEP,
                    environment.simulation.max_step,
                ):
                    running = False
                    state = environment.simulation.snapshot()
                    state["running"] = False
                    await websocket.send_json({
                        "reward": 0.0,
                        "done": True,
                        "simulation": state,
                    })
                    break
                _, reward, done, state = environment.step(0)
                state["running"] = not done
                if done:
                    running = False
            await websocket.send_json({"reward": reward, "done": done, "simulation": state})
            if done:
                break
            await asyncio.sleep(STREAM_INTERVAL_SECONDS)
    except (WebSocketDisconnect, RuntimeError):
        return
