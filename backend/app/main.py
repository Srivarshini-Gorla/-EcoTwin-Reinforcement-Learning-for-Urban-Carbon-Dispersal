from __future__ import annotations
import asyncio

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .rl_environment import EcoTwinEnv


app = FastAPI(
    title="EcoTwin API",
    version="1.0.0",
    description="Live traffic, carbon, and reinforcement-learning control API",
)
app.add_middleware(
    CORSMiddleware,
    
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

environment = EcoTwinEnv()
running = True
lock = asyncio.Lock()


@app.get("/api/health")
async def health():
    return {"status": "ok", "running": running}


@app.post("/api/simulation/reset")
async def reset_simulation():
    global running
    async with lock:
        running = True
        state = environment.reset()
    snapshot = environment.simulation.snapshot()
    snapshot["running"] = True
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
            snapshot = environment.simulation.snapshot()
            snapshot["running"] = False
            return {"running": False, "simulation": snapshot}
        _, reward, done, state = environment.step(action)
        running = not done
    state["running"] = running
    return {"reward": reward, "done": done, "running": running, "simulation": state}


@app.post("/api/simulation/control")
async def set_control(intersection_id: str, phase: int):
    if phase < 0 or phase > 3:
        raise HTTPException(status_code=422, detail="phase must be between 0 and 3")
    async with lock:
        changed = environment.simulation.set_phase(intersection_id, phase)
        state = environment.simulation.snapshot()
    state["running"] = running
    return {"changed": changed, "simulation": state}


@app.get("/api/simulation/state")
async def get_state():
    async with lock:
        state = environment.simulation.snapshot()
    state["running"] = running
    return state


@app.get("/api/simulation/status")
async def get_simulation_status():
    async with lock:
        return {"running": running, "current_state": environment.simulation.snapshot()}


@app.websocket("/ws/simulation")
async def simulation_stream(websocket: WebSocket):
    global running
    await websocket.accept()
    try:
        while True:
            async with lock:
                if not running:
                    break
                _, reward, done, state = environment.step(0)
                state["running"] = not done
                if done:
                    running = False
            await websocket.send_json({"reward": reward, "done": done, "simulation": state})
            if done:
                break
            await asyncio.sleep(0.5)
    except WebSocketDisconnect:
        return
