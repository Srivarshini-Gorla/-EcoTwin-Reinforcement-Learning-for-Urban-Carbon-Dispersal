# EcoTwin

EcoTwin is a real-time urban carbon dispersal simulation dashboard. It combines a
mock SUMO traffic engine, a Gym-style reinforcement-learning environment, a FastAPI
streaming backend, and a React map dashboard.

## Features

- Deterministic 3x3 traffic grid with 24 vehicles and 36 RL control actions
- Vehicle wait-time decay, cumulative emissions, throughput, and carbon-hotspot metrics
- Gym-style observations and a multi-objective reinforcement-learning reward
- FastAPI REST control endpoints and reconnectable WebSocket state streaming
- Pause, resume, reset, and per-intersection traffic-light controls
- Responsive React dashboard with vehicle, stopped-vehicle, and carbon heatmap visualization
- Docker support with backend health checks and configurable CORS streaming

## API

- `GET /api/health` - service and simulation status
- `GET /api/simulation/state` - complete dashboard snapshot
- `GET /api/simulation/status` - running state and current snapshot
- `POST /api/simulation/reset` - reset the deterministic simulation
- `POST /api/simulation/pause` - pause live and WebSocket stepping
- `POST /api/simulation/resume` - resume or reset a completed episode
- `POST /api/simulation/step?action=<0-35>` - execute one RL action
- `POST /api/simulation/control?intersection_id=i-0-0&phase=<0-3>` - set one light
- `WS /ws/simulation` - live simulation and reward stream

## Quick start

### Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000/docs` for the API documentation.

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

The dashboard requires Node.js 18 or newer and npm 9 or newer. To run both
services in containers, use `docker compose up --build` from the project root.

## Development notes

The backend is deterministic at the simulation level, so repeated seeds produce
repeatable vehicle and reward trajectories for tests and local demonstrations.
Set `CORS_ORIGINS` to a comma-separated list when serving the dashboard from a
different origin. `STREAM_INTERVAL_SECONDS` controls update frequency, while
`MAX_STREAM_STEP` caps automatic WebSocket stepping for long-running sessions.
