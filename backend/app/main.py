from __future__ import annotations

import asyncio

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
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
    return {"state": state.tolist(), "simulation": environment.simulation.snapshot()}


@app.post("/api/simulation/step")
async def step_simulation(action: int = 0):
    async with lock:
        if not running:
            return {"running": False, "simulation": environment.simulation.snapshot()}
        _, reward, done, state = environment.step(action)
    return {"reward": reward, "done": done, "running": not done, "simulation": state}


@app.post("/api/simulation/control")
async def set_control(intersection_id: str, phase: int):
    async with lock:
        changed = environment.simulation.set_phase(intersection_id, phase)
        state = environment.simulation.snapshot()
    return {"changed": changed, "simulation": state}


@app.get("/api/simulation/state")
async def get_state():
    async with lock:
        state = environment.simulation.snapshot()
    return state


@app.websocket("/ws/simulation")
async def simulation_stream(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            async with lock:
                _, reward, done, state = environment.step(0)
            await websocket.send_json({"reward": reward, "done": done, "simulation": state})
            await asyncio.sleep(0.5)
    except WebSocketDisconnect:
        return
