import React, { useEffect, useMemo, useRef, useState } from "react";
// Dashboard module: renders live simulation metrics, controls, and vehicle map.
import { createRoot } from "react-dom/client";
import "./styles.css";

const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";
const WS_URL = API_URL.replace(/^http/, "ws");

const emptyState = {
  step: 0,
  running: false,
  vehicles: [],
  intersections: [],
  carbon_cells: [],
  metrics: {
    total_co2: 0,
    average_wait: 0,
    active_vehicles: 0,
    stopped_vehicles: 0,
  },
};

function MetricCard({ label, value, unit, tone }) {
  return (
    <article className={`metric-card ${tone}`}>
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{unit}</small>
    </article>
  );
}

function MapCanvas({ state }) {
  const canvasRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const context = canvas.getContext("2d");
    if (!context) return;
    const width = canvas.width;
    const height = canvas.height;
    context.clearRect(0, 0, width, height);

    context.fillStyle = "#091523";
    context.fillRect(0, 0, width, height);

    context.strokeStyle = "#1b3044";
    context.lineWidth = 18;
    for (let index = 0; index < 4; index += 1) {
      const position = (index + 0.5) * (width / 4);
      context.beginPath();
      context.moveTo(position, 0);
      context.lineTo(position, height);
      context.stroke();
      context.beginPath();
      context.moveTo(0, position);
      context.lineTo(width, position);
      context.stroke();
    }

    for (const cell of state.carbon_cells) {
      const x = (cell.x + 0.5) * width;
      const y = (cell.y + 0.5) * height;
      const radius = 48 + cell.intensity * 45;
      const gradient = context.createRadialGradient(x, y, 2, x, y, radius);
      gradient.addColorStop(0, `rgba(255, 180, 42, ${0.72 * cell.intensity})`);
      gradient.addColorStop(0.45, `rgba(255, 86, 52, ${0.48 * cell.intensity})`);
      gradient.addColorStop(1, "rgba(255, 86, 52, 0)");
      context.fillStyle = gradient;
      context.beginPath();
      context.arc(x, y, radius, 0, Math.PI * 2);
      context.fill();
    }

    for (const vehicle of state.vehicles) {
      const x = (vehicle.x + 0.52) / 1.04 * width;
      const y = (vehicle.y + 0.52) / 1.04 * height;
      context.fillStyle = vehicle.stopped ? "#ffbf3f" : "#44d7c2";
      context.shadowColor = context.fillStyle;
      context.shadowBlur = 8;
      context.beginPath();
      context.arc(x, y, 4.5, 0, Math.PI * 2);
      context.fill();
    }
    context.shadowBlur = 0;
  }, [state]);

  return (
    <section className="map-panel">
      <div className="panel-heading">
        <div>
          <span className="eyebrow">LIVE DIGITAL TWIN</span>
          <h2>Urban Mobility Grid</h2>
        </div>
        <span className="live-pill"><i /> Streaming</span>
      </div>
      <div className="canvas-wrap">
        <canvas ref={canvasRef} width="760" height="500" />
        <div className="map-legend">
          <span><i className="car moving" /> Moving</span>
          <span><i className="car stopped" /> Stopped</span>
          <span><i className="carbon" /> CO₂ hotspot</span>
        </div>
      </div>
    </section>
  );
}

function Controls({ state, onReset, onPhase }) {
  const phaseLabels = ["NS green", "NS yellow", "EW green", "EW yellow"];
  return (
    <aside className="controls-panel">
      <div className="panel-heading">
        <div>
          <span className="eyebrow">RL CONTROL</span>
          <h2>Traffic Lights</h2>
        </div>
        <button className="reset-button" onClick={onReset}>Reset</button>
      </div>
      <div className="intersection-grid">
        {state.intersections.map((intersection) => (
          <div className="intersection-card" key={intersection.id}>
            <div className="signal">
              <span className={intersection.phase === 0 ? "green on" : "green"} />
              <span className={intersection.phase === 1 ? "yellow on" : "yellow"} />
              <span className={intersection.phase === 2 ? "green on" : "green"} />
            </div>
            <div>
              <strong>{intersection.id.toUpperCase()}</strong>
              <small>{phaseLabels[intersection.phase]}</small>
            </div>
            <button
              className="phase-button"
              onClick={() => onPhase(intersection.id, (intersection.phase + 2) % 4)}
              aria-label={`Change ${intersection.id} phase`}
            >
              Change
            </button>
          </div>
        ))}
      </div>
    </aside>
  );
}

function App() {
  const [state, setState] = useState(emptyState);
  const [connected, setConnected] = useState(false);
  const [reward, setReward] = useState(0);
  const [error, setError] = useState("");
  const reconnectTimer = useRef(null);

  useEffect(() => {
    let disposed = false;
    let socket;

    async function loadState() {
      try {
        const response = await fetch(`${API_URL}/api/simulation/state`);
        if (!response.ok) throw new Error(`State request failed (${response.status})`);
        const initialState = await response.json();
        if (disposed) return;
        setState(initialState);
        setError("");
      } catch (loadError) {
        if (disposed) return;
        setConnected(false);
        setError(loadError.message);
      }
    }

    function connect() {
      if (disposed) return;
      socket = new WebSocket(`${WS_URL}/ws/simulation`);
      socket.onopen = () => {
        setConnected(true);
        setError("");
      };
      socket.onclose = () => {
        setConnected(false);
        reconnectTimer.current = window.setTimeout(connect, 1500);
      };
      socket.onerror = () => socket.close();
      socket.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data);
          setState(payload.simulation);
          setReward(payload.reward);
        } catch {
          setConnected(false);
          setError("Received an invalid simulation update.");
        }
      };
    }

    loadState();
    connect();
    return () => {
      disposed = true;
      window.clearTimeout(reconnectTimer.current);
      socket?.close();
    };
  }, []);

  const statusText = useMemo(() => connected ? "System connected" : "Connecting...", [connected]);

  async function resetSimulation() {
    try {
      const response = await fetch(`${API_URL}/api/simulation/reset`, { method: "POST" });
      if (!response.ok) throw new Error("Failed to reset simulation");
      setState((await response.json()).simulation);
      setError("");
    } catch (resetError) {
      setError(resetError.message);
    }
  }

  async function changePhase(intersectionId, phase) {
    try {
      const response = await fetch(
        `${API_URL}/api/simulation/control?intersection_id=${encodeURIComponent(intersectionId)}&phase=${phase}`,
        { method: "POST" },
      );
      if (!response.ok) throw new Error("Failed to change traffic phase");
      setState((await response.json()).simulation);
      setError("");
    } catch (controlError) {
      setError(controlError.message);
    }
  }

  async function setRunning(running) {
    try {
      const response = await fetch(
        `${API_URL}/api/simulation/${running ? "resume" : "pause"}`,
        { method: "POST" },
      );
      if (!response.ok) throw new Error("Failed to update simulation");
      setState((await response.json()).simulation);
      setError("");
    } catch (runningError) {
      setError(runningError.message);
    }
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">E</div>
          <div>
            <strong>EcoTwin</strong>
            <span>Urban Carbon Intelligence</span>
          </div>
        </div>
        <div className="status">
          <span className={connected ? "status-dot online" : "status-dot"} />
          {statusText}
          <span className="divider" />
          <span>Step {state.step.toLocaleString()}</span>
          <button
            className="run-button"
            type="button"
            onClick={() => setRunning(!state.running)}
            aria-label={state.running ? "Pause simulation" : "Resume simulation"}
          >
            {state.running ? "Pause" : "Resume"}
          </button>
        </div>
      </header>

      <section className="metric-row">
        <MetricCard label="Carbon emitted" value={state.metrics.total_co2.toFixed(1)} unit="kg CO₂" tone="orange" />
        <MetricCard label="Average wait" value={state.metrics.average_wait.toFixed(2)} unit="sec / vehicle" tone="teal" />
        <MetricCard label="Active vehicles" value={state.metrics.active_vehicles} unit="on the grid" tone="blue" />
        <MetricCard label="Stopped vehicles" value={state.metrics.stopped_vehicles} unit="waiting at signals" tone="purple" />
        <MetricCard label="Agent reward" value={reward.toFixed(2)} unit="multi-objective" tone="purple" />
      </section>

      {error && <div className="error-banner" role="alert">{error}</div>}

      <section className="workspace">
        <MapCanvas state={state} />
        <Controls state={state} onReset={resetSimulation} onPhase={changePhase} />
      </section>
    </main>
  );
}

createRoot(document.getElementById("root")).render(<App />);
