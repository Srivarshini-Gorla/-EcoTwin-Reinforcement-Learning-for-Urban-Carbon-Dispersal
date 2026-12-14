# EcoTwin

EcoTwin is a real-time urban carbon dispersal simulation dashboard. It combines a
mock SUMO traffic engine, a Gym-style reinforcement-learning environment, a FastAPI
streaming backend, and a React map dashboard.

## Features

- 3x3 simulated intersection grid with moving vehicles and traffic lights
- Multi-objective reward based on wait time and localized carbon buildup
- FastAPI REST endpoints and WebSocket live-state streaming
- React dashboard with Leaflet-compatible grid map and carbon heatmap
- Docker support for reproducible startup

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
