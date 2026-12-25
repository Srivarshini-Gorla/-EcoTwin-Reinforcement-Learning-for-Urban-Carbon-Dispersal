import React, { useEffect, useMemo, useRef, useState } from "react";
// Dashboard module: renders live simulation metrics, controls, and vehicle map.
import { createRoot } from "react-dom/client";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import "./styles.css";

const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";
const WS_URL = API_URL.replace(/^http/, "ws");
const MAP_TILE_URL = import.meta.env.VITE_MAP_TILE_URL || "";
const MAP_TILE_ATTRIBUTION = import.meta.env.VITE_MAP_ATTRIBUTION || "";
const VEHICLE_TYPE_COLORS = {
  car: "#58a6dc",
  bus: "#9a87dc",
  truck: "#f6a64a",
  taxi: "#46c9b1",
};

// Map marker colors are centralised so vehicle legends and canvas markers stay aligned.

async function fetchApiJson(url) {
  const response = await fetch(url);
  let payload;
  try {
    payload = await response.json();
  } catch {
    throw new Error("The EcoTwin API returned an invalid response.");
  }
  if (!response.ok) {
    throw new Error(payload.detail || `Request failed (${response.status})`);
  }
  return payload;
}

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

    const gridSize = Math.round(Math.sqrt(state.intersections.length || 9));
    context.strokeStyle = "#1b3044";
    context.lineWidth = 18;
    for (let index = 0; index < gridSize; index += 1) {
      const position = -0.5 + (index + 0.5) / gridSize;
      const x = ((position + 0.52) / 1.04) * width;
      const y = ((position + 0.52) / 1.04) * height;
      context.beginPath();
      context.moveTo(x, 0);
      context.lineTo(x, height);
      context.stroke();
      context.beginPath();
      context.moveTo(0, y);
      context.lineTo(width, y);
      context.stroke();
    }

    for (const intersection of state.intersections) {
      const worldX = -0.5 + (intersection.col + 0.5) / gridSize;
      const worldY = -0.5 + (intersection.row + 0.5) / gridSize;
      const x = ((worldX + 0.52) / 1.04) * width;
      const y = ((worldY + 0.52) / 1.04) * height;
      context.fillStyle = "#36546a";
      context.beginPath();
      context.arc(x, y, 7, 0, Math.PI * 2);
      context.fill();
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
          <h2>City Roadmap &amp; Live Traffic</h2>
        </div>
        <span className="live-pill"><i /> Streaming</span>
      </div>
      <div className="canvas-wrap">
        <canvas
          ref={canvasRef}
          width="760"
          height="500"
          role="img"
          aria-label="City road grid showing live vehicles and carbon hotspots"
        />
        <div className="map-legend">
          <span><i className="car moving" /> Moving</span>
          <span><i className="car stopped" /> Stopped</span>
          <span><i className="carbon" /> CO₂ hotspot</span>
        </div>
      </div>
    </section>
  );
}

function LocationSearch({ label, location, onSelect, geocoderConfigured }) {
  const inputId = `location-${label.toLowerCase().replace(/\s+/g, "-")}`;
  const [query, setQuery] = useState("");
  const [locations, setLocations] = useState([]);
  const [selectedIndex, setSelectedIndex] = useState("");
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState("");

  async function searchLocations(event) {
    event.preventDefault();
    const searchTerm = query.trim();
    if (searchTerm.length < 2) {
      setError("Enter at least two characters to search.");
      return;
    }

    setSearching(true);
    setError("");
    setLocations([]);
    setSelectedIndex("");
    onSelect(null);
    try {
      const params = new URLSearchParams({ q: searchTerm });
      const result = await fetchApiJson(`${API_URL}/api/locations/search?${params}`);
      setLocations(result.locations);
      if (result.locations.length === 0) setError("No matching places found.");
    } catch (searchError) {
      setError(searchError.message);
    } finally {
      setSearching(false);
    }
  }

  function chooseLocation(event) {
    const index = event.target.value;
    setSelectedIndex(index);
    const selectedLocation = index === "" ? null : locations[Number(index)];
    onSelect(selectedLocation);
    if (selectedLocation) setQuery(selectedLocation.label);
  }

  return (
    <div className="location-search">
      <form onSubmit={searchLocations}>
        <label htmlFor={inputId}>{label}</label>
        <div className="location-search-controls">
          <input
            id={inputId}
            type="search"
            autoComplete="off"
            value={query}
            placeholder="Search a city, address, or place"
            onChange={(event) => {
              setQuery(event.target.value);
              setLocations([]);
              setSelectedIndex("");
              setError("");
              onSelect(null);
            }}
          />
          <button type="submit" disabled={!geocoderConfigured || searching}>
            {searching ? "Searching..." : "Search"}
          </button>
        </div>
      </form>
      {locations.length > 0 && (
        <label className="location-result-label" htmlFor={`${inputId}-result`}>
          Choose a matching place
          <select id={`${inputId}-result`} value={selectedIndex} onChange={chooseLocation}>
            <option value="">Select a result</option>
            {locations.map((item, index) => (
              <option key={`${item.latitude},${item.longitude},${index}`} value={index}>
                {item.label} ({item.category})
              </option>
            ))}
          </select>
        </label>
      )}
      {location && (
        <p className="selected-location">
          Selected: {location.label} · {location.category} · {location.latitude.toFixed(5)}, {location.longitude.toFixed(5)}
        </p>
      )}
      {error && <p className="route-error" role="alert">{error}</p>}
    </div>
  );
}

function RouteMap({ route, origin, destination }) {
  const mapElementRef = useRef(null);
  const mapRef = useRef(null);

  useEffect(() => {
    if (!mapElementRef.current) return undefined;
    const map = L.map(mapElementRef.current, { scrollWheelZoom: false }).setView([20, 0], 2);
    if (MAP_TILE_URL && MAP_TILE_ATTRIBUTION) {
      L.tileLayer(MAP_TILE_URL, {
        maxZoom: 19,
        attribution: MAP_TILE_ATTRIBUTION,
      }).addTo(map);
    }
    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return undefined;
    const overlays = L.layerGroup().addTo(map);
    if (origin) {
      L.circleMarker([origin.latitude, origin.longitude], {
        radius: 8,
        color: "#07111f",
        weight: 2,
        fillColor: "#55dab7",
        fillOpacity: 1,
      }).addTo(overlays);
    }
    if (destination) {
      L.circleMarker([destination.latitude, destination.longitude], {
        radius: 8,
        color: "#07111f",
        weight: 2,
        fillColor: "#ffbf3f",
        fillOpacity: 1,
      }).addTo(overlays);
    }
    if (route?.coordinates?.length > 1) {
      const points = route.coordinates.map(([longitude, latitude]) => [latitude, longitude]);
      const line = L.polyline(points, { color: "#43cdb5", weight: 6, opacity: 0.9 }).addTo(overlays);
      map.fitBounds(line.getBounds(), { padding: [28, 28] });
    } else if (origin && destination) {
      map.fitBounds(
        [
          [origin.latitude, origin.longitude],
          [destination.latitude, destination.longitude],
        ],
        { padding: [28, 28] },
      );
    } else if (origin || destination) {
      const place = origin || destination;
      map.setView([place.latitude, place.longitude], 13);
    }
    return () => overlays.remove();
  }, [route, origin, destination]);

  return (
    <div className="route-map-frame">
      <div
        className="route-map"
        ref={mapElementRef}
        role="application"
        aria-label="Interactive map displaying selected locations and the recommended route"
      />
      {(!MAP_TILE_URL || !MAP_TILE_ATTRIBUTION) && (
        <p className="map-configuration-note">
          Configure a self-hosted VITE_MAP_TILE_URL and its VITE_MAP_ATTRIBUTION to display map tiles.
        </p>
      )}
      <div className="route-map-legend">
        <span><i className="origin-marker" /> Origin</span>
        <span><i className="destination-marker" /> Destination</span>
        <span><i className="route-marker" /> Selected route</span>
      </div>
    </div>
  );
}

function RoutePlanner() {
  const [routingConfig, setRoutingConfig] = useState(null);
  const [configurationError, setConfigurationError] = useState("");
  const [origin, setOrigin] = useState(null);
  const [destination, setDestination] = useState(null);
  const [routeData, setRouteData] = useState(null);
  const [selectedRouteIndex, setSelectedRouteIndex] = useState(0);
  const [findingRoute, setFindingRoute] = useState(false);
  const [routeError, setRouteError] = useState("");

  useEffect(() => {
    let active = true;
    fetchApiJson(`${API_URL}/api/routing/config`)
      .then((config) => {
        if (active) setRoutingConfig(config);
      })
      .catch((error) => {
        if (active) setConfigurationError(error.message);
      });
    return () => {
      active = false;
    };
  }, []);

  function updateOrigin(location) {
    setOrigin(location);
    setRouteData(null);
    setRouteError("");
  }

  function updateDestination(location) {
    setDestination(location);
    setRouteData(null);
    setRouteError("");
  }

  async function findRoutes() {
    if (!origin || !destination) {
      setRouteError("Search for and select both an origin and a destination.");
      return;
    }
    setFindingRoute(true);
    setRouteError("");
    const params = new URLSearchParams({
      origin_lat: String(origin.latitude),
      origin_lon: String(origin.longitude),
      destination_lat: String(destination.latitude),
      destination_lon: String(destination.longitude),
    });
    try {
      const result = await fetchApiJson(`${API_URL}/api/routing/route?${params}`);
      setRouteData(result);
      setSelectedRouteIndex(result.selected_route_index);
    } catch (error) {
      setRouteData(null);
      setRouteError(error.message);
    } finally {
      setFindingRoute(false);
    }
  }

  const selectedRoute = routeData?.routes?.[selectedRouteIndex] || null;
  const servicesReady = Boolean(routingConfig?.geocoder_configured && routingConfig?.router_configured);

  return (
    <section className="route-planner-panel">
      <div className="panel-heading">
        <div>
          <span className="eyebrow">REAL-WORLD ROUTING · SELF-HOSTED SERVICES</span>
          <h2>Find a lower-delay route</h2>
        </div>
        <span className={`route-service-pill ${servicesReady ? "ready" : ""}`}>
          {servicesReady ? "Services ready" : "Setup required"}
        </span>
      </div>
      <div className="route-planner-content">
        <div className="route-search-panel">
          <p className="route-privacy-note">
            Searches are sent only to your configured self-hosted services; no public geocoder or router is used.
          </p>
          {configurationError && <p className="route-error" role="alert">{configurationError}</p>}
          {routingConfig && (!routingConfig.geocoder_configured || !routingConfig.router_configured) && (
            <p className="route-setup-note">
              Configure GEOCODER_URL and ROUTER_URL for local Nominatim-compatible and OSRM-compatible services.
            </p>
          )}
          <LocationSearch
            label="Starting location"
            location={origin}
            onSelect={updateOrigin}
            geocoderConfigured={Boolean(routingConfig?.geocoder_configured)}
          />
          <LocationSearch
            label="Destination"
            location={destination}
            onSelect={updateDestination}
            geocoderConfigured={Boolean(routingConfig?.geocoder_configured)}
          />
          <button
            className="route-submit-button"
            type="button"
            onClick={findRoutes}
            disabled={!servicesReady || !origin || !destination || findingRoute}
          >
            {findingRoute ? "Finding routes..." : "Find route alternatives"}
          </button>
          {routeError && <p className="route-error" role="alert">{routeError}</p>}
          {routeData && (
            <>
              <p className="route-traffic-note" role="status">
                {routeData.traffic_aware
                  ? "Your router reports traffic-aware travel-time estimates."
                  : "Live traffic costs are not enabled; estimates use the configured router's road profile."}
              </p>
              <div className="route-alternatives" aria-label="Available routes">
                {routeData.routes.map((route, index) => (
                  <button
                    className={`route-alternative ${selectedRouteIndex === index ? "selected" : ""}`}
                    key={`${route.distance_m}-${route.duration_s}-${index}`}
                    type="button"
                    aria-pressed={selectedRouteIndex === index}
                    onClick={() => setSelectedRouteIndex(index)}
                  >
                    <strong>{index === 0 ? "Fastest estimate" : `Alternative ${index}`}</strong>
                    <span>{(route.distance_m / 1000).toFixed(1)} km · {Math.round(route.duration_s / 60)} min</span>
                  </button>
                ))}
              </div>
            </>
          )}
        </div>
        <div className="route-map-panel">
          <RouteMap route={selectedRoute} origin={origin} destination={destination} />
          {selectedRoute && (
            <p className="route-summary">
              Selected route: {(selectedRoute.distance_m / 1000).toFixed(1)} km,
              approximately {Math.round(selectedRoute.duration_s / 60)} minutes.
            </p>
          )}
        </div>
      </div>
    </section>
  );
}

function VehicleFleet({ vehicles }) {
  const [typeFilter, setTypeFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const counts = vehicles.reduce((summary, vehicle) => {
    const type = vehicle.type || "unknown";
    summary[type] = (summary[type] || 0) + 1;
    return summary;
  }, {});
  const types = Object.entries(counts).sort(([first], [second]) => first.localeCompare(second));
  const filteredVehicles = vehicles.filter((vehicle) => {
    const matchesType = typeFilter === "all" || (vehicle.type || "unknown") === typeFilter;
    const matchesStatus = statusFilter === "all"
      || (statusFilter === "stopped" ? vehicle.stopped : !vehicle.stopped);
    return matchesType && matchesStatus;
  });

  return (
    <section className="fleet-panel">
      <div className="panel-heading">
        <div>
          <span className="eyebrow">FLEET BREAKDOWN</span>
          <h2>Vehicle Types &amp; Details</h2>
        </div>
        <span className="vehicle-total">{filteredVehicles.length} of {vehicles.length} shown</span>
      </div>
      <div className="fleet-content">
        <div className="fleet-types">
          <h3>Fleet composition</h3>
          {types.length === 0 ? (
            <p className="empty-fleet">Waiting for simulation data.</p>
          ) : types.map(([type, count]) => {
            const color = VEHICLE_TYPE_COLORS[type] || "#829aac";
            const share = (count / vehicles.length) * 100;
            return (
              <div className="fleet-type" key={type}>
                <div className="fleet-type-label">
                  <i style={{ backgroundColor: color }} />
                  <strong>{type}</strong>
                  <span>{count}</span>
                </div>
                <div
                  className="composition-track"
                  role="progressbar"
                  aria-label={`${type} share of fleet`}
                  aria-valuemin="0"
                  aria-valuemax={vehicles.length}
                  aria-valuenow={count}
                >
                  <span style={{ width: `${share}%`, backgroundColor: color }} />
                </div>
              </div>
            );
          })}
        </div>
        <div className="vehicle-table-wrap">
          <div className="vehicle-filters">
            <label>
              Vehicle type
              <select value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)}>
                <option value="all">All types</option>
                {types.map(([type]) => <option key={type} value={type}>{type}</option>)}
              </select>
            </label>
            <label>
              Traffic status
              <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
                <option value="all">All statuses</option>
                <option value="moving">Moving</option>
                <option value="stopped">Stopped</option>
              </select>
            </label>
          </div>
          <table>
            <thead>
              <tr>
                <th scope="col">Vehicle</th>
                <th scope="col">Type</th>
                <th scope="col">Heading</th>
                <th scope="col">Speed (sim.)</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {filteredVehicles.map((vehicle) => (
                <tr key={vehicle.id}>
                  <td>{vehicle.id}</td>
                  <td>
                    <span
                      className="vehicle-type-chip"
                      style={{ "--vehicle-color": VEHICLE_TYPE_COLORS[vehicle.type] || "#829aac" }}
                    >
                      {vehicle.type || "unknown"}
                    </span>
                  </td>
                  <td>{vehicle.direction}</td>
                  <td>{vehicle.speed.toFixed(3)} u/step</td>
                  <td>
                    <span className={`vehicle-state ${vehicle.stopped ? "stopped" : "moving"}`}>
                      {vehicle.stopped ? "Stopped" : "Moving"}
                    </span>
                  </td>
                </tr>
              ))}
              {filteredVehicles.length === 0 && (
                <tr>
                  <td colSpan="5">No vehicles match these filters.</td>
                </tr>
              )}
            </tbody>
          </table>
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
      <RoutePlanner />
      <VehicleFleet vehicles={state.vehicles} />
    </main>
  );
}

createRoot(document.getElementById("root")).render(<App />);
