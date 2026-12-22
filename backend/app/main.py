from __future__ import annotations

# API module: exposes REST controls and a reconnectable live simulation stream.
import asyncio
import os

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .rl_environment import EcoTwinEnv


app = FastAPI(
    title="EcoTwin API",
    version="1.1.0",
    description="Real-time urban traffic, carbon, and reinforcement-learning control API",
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
        "max_step": environment.simulation.max_step,
        "stream_limit": min(MAX_STREAM_STEP, environment.simulation.max_step),
        "stream_interval_seconds": STREAM_INTERVAL_SECONDS,
        "current_step": snapshot["step"],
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
