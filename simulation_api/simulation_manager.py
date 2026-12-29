import threading
import time

import traci

from sumo_controller import SumoController
from emission_collector import EmissionCollector
from emission_grid import EmissionGrid
from geo_utils import GeoMapper
import signal_data as sd


class SimulationError(Exception):
    """Raised for invalid requests (double start, unknown mode, SUMO failed to start)."""


# True = available now. The RL mode is switched on in Week 3.
MODES = {"fixed": True, "rl": False}


def _cleanup_traci():
    try:
        traci.close()
    except Exception:
        pass


class SimulationManager:
    """Owns the one SUMO simulation. A background thread steps it and caches a snapshot.

    Only the worker thread touches SUMO after start(). Other threads (the API) read
    get_snapshot() / status(), which are plain cached data.
    """

    def __init__(self):
        self._lock = threading.RLock()
        self._thread = None
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._state = "idle"        # idle, running, paused, finished, stopped, error
        self._mode = None
        self._last_error = None
        self._snapshot = None
        self._settings = {}
        self._step = 0
        self._max_steps = 590
        self._steps_per_second = 10.0
        self._heat_every = 5
        self._heat = None
        self._ctrl = None
        self._collector = None
        self._grid = None
        self._mapper = None

    # ---------- public API ----------
    def start(self, mode="fixed", steps_per_second=10.0, max_steps=590, gui=False):
        with self._lock:
            if self._state in ("running", "paused"):
                raise SimulationError("A simulation is already running. Stop it first.")
            if mode not in MODES:
                raise SimulationError(f"Unknown mode '{mode}'. Choose from {list(MODES)}.")
            if not MODES[mode]:
                raise SimulationError(f"Mode '{mode}' is not available yet.")

            _cleanup_traci()
            try:
                if self._mapper is None:
                    self._mapper = GeoMapper()
                ctrl = SumoController(gui=gui)
                ctrl.start()
                self._apply_fixed_time()
                collector = EmissionCollector()
                collector.start()
                grid = EmissionGrid(cell_size=50.0, decay=0.98, tl_radius=60.0)
                grid.start()
            except Exception as e:
                _cleanup_traci()
                self._state = "error"
                self._last_error = str(e)
                raise SimulationError(f"Could not start SUMO: {e}")

            self._ctrl, self._collector, self._grid = ctrl, collector, grid
            self._mode = mode
            self._max_steps = int(max_steps)
            self._steps_per_second = float(steps_per_second)
            self._settings = {"mode": mode, "steps_per_second": steps_per_second,
                              "max_steps": max_steps, "gui": gui}
            self._step = 0
            self._heat = None
            self._last_error = None
            self._stop_event = threading.Event()
            self._pause_event = threading.Event()
            self._state = "running"
            self._snapshot = self._build_snapshot()
            self._thread = threading.Thread(
                target=self._run, args=(self._stop_event, self._pause_event), daemon=True)
            self._thread.start()
            return self.status()

    def stop(self):
        with self._lock:
            thread = self._thread
            was_active = self._state in ("running", "paused")
            self._stop_event.set()
            self._pause_event.clear()
        if thread is not None and thread.is_alive():
            thread.join(timeout=15)
        with self._lock:
            _cleanup_traci()
            self._thread = None
            self._state = "stopped" if was_active else "idle"
            return self.status()

    def pause(self):
        with self._lock:
            if self._state != "running":
                raise SimulationError("Simulation is not running.")
            self._pause_event.set()
            self._state = "paused"
            return self.status()

    def resume(self):
        with self._lock:
            if self._state != "paused":
                raise SimulationError("Simulation is not paused.")
            self._pause_event.clear()
            self._state = "running"
            return self.status()

    def reset(self):
        with self._lock:
            settings = dict(self._settings)
        self.stop()
        return self.start(**settings)

    def status(self):
        with self._lock:
            snap = self._snapshot
            return {
                "state": self._state,
                "mode": self._mode,
                "step": self._step,
                "max_steps": self._max_steps,
                "sim_time": snap["time"] if snap else 0,
                "steps_per_second": self._steps_per_second,
                "error": self._last_error,
            }

    def get_snapshot(self):
        """Latest cached snapshot, or None if nothing has run yet. Never touches SUMO."""
        with self._lock:
            if self._snapshot is None:
                return None
            snap = dict(self._snapshot)
            snap["state"] = self._state
            return snap

    # ---------- internals ----------
    def _apply_fixed_time(self, green=30.0, yellow=3.0):
        for tl in traci.trafficlight.getIDList():
            logic = traci.trafficlight.getAllProgramLogics(tl)[0]
            for ph in logic.phases:
                s = ph.state.lower()
                d = yellow if ("y" in s or "g" not in s) else green
                ph.duration = d
                ph.minDur = d
                ph.maxDur = d
            traci.trafficlight.setProgramLogic(tl, logic)
            traci.trafficlight.setPhase(tl, 0)

    def _run(self, stop_event, pause_event):
        delay = 0.0 if self._steps_per_second <= 0 else 1.0 / self._steps_per_second
        try:
            while not stop_event.is_set():
                if pause_event.is_set():
                    time.sleep(0.05)
                    continue
                if self._step >= self._max_steps:
                    break
                t0 = time.time()
                self._ctrl.step()
                self._collector.update()
                self._grid.update()
                self._step += 1
                snap = self._build_snapshot()
                with self._lock:
                    self._snapshot = snap
                if delay:
                    left = delay - (time.time() - t0)
                    if left > 0:
                        stop_event.wait(left)
        except Exception as e:
            with self._lock:
                self._state = "error"
                self._last_error = str(e)
        finally:
            _cleanup_traci()
            with self._lock:
                if self._state in ("running", "paused") and not stop_event.is_set():
                    self._state = "finished"

    def _heatmap_geo(self):
        cells = []
        for c in self._grid.get_heatmap():
            if c["level"] < 0.02:
                continue
            lat, lon = self._mapper.xy_to_latlon(c["x"], c["y"])
            cells.append({"lat": round(lat, 7), "lon": round(lon, 7),
                          "level": c["level"], "intensity_g": c["intensity_g"],
                          "cumulative_g": c["cumulative_g"]})
        return cells

    def _build_snapshot(self):
        ctrl = self._ctrl
        vehicles = self._mapper.vehicles_to_geo(ctrl.get_vehicle_data())
        n = len(vehicles)
        if self._heat is None or self._step % self._heat_every == 0:
            self._heat = self._heatmap_geo()
        return {
            "mode": self._mode,
            "step": self._step,
            "time": ctrl.get_time(),
            "vehicles": vehicles,
            "signals": ctrl.get_traffic_light_states(),
            "intersections": sd.get_intersection_metrics(),
            "intersection_pollution": self._grid.get_intersection_pollution(),
            "metrics": {
                "vehicle_count": n,
                "average_speed": round(sum(v["speed"] for v in vehicles) / n, 2) if n else 0.0,
                "average_wait_time": round(sum(v["waiting_time"] for v in vehicles) / n, 2) if n else 0.0,
                "total_queue": ctrl.get_total_queue(),
                "co2_now_mg_per_s": round(sum(v["co2"] for v in vehicles), 2),
                "co2_total_g": round(self._collector.total_mg / 1000.0, 2),
            },
            "heatmap": self._heat,
        }


_manager = None
_manager_lock = threading.Lock()


def get_manager():
    """The single SimulationManager for this process."""
    global _manager
    with _manager_lock:
        if _manager is None:
            _manager = SimulationManager()
        return _manager
