"""Reads SUMO and builds the agent's observation.

18 values per intersection, each scaled to [0, 1], intersections sorted by id:
    0-3    vehicles on the N, E, S, W approach
    4-7    queue (stopped vehicles) per approach
    8-11   mean waiting time per approach
    12     CO2 rate on the approaches, averaged over the decision interval
    13     local pollution estimate
    14-15  one-hot of the current (or next, during yellow) green: NS, EW
    16     1 while the signal is yellow
    17     how long the current green has lasted

Local pollution is a decaying sum of emissions on the approaches. It estimates
emission intensity; it does not model atmospheric dispersion.
"""
import numpy as np
from gymnasium import spaces

from action_space import APPROACHES
from config import MAX_GREEN_SECONDS
from reward_function import TrafficState

FEATURES_PER_INTERSECTION = 18
VEHICLE_SPACE_M = 7.5            # car length + gap in a standing queue
MAX_WAIT_S = 90.0
MAX_CO2_RATE = 100_000.0         # mg/s on one intersection's approaches
POLLUTION_DECAY = 0.98           # per second, same as the simulation's heatmap
MAX_POLLUTION = MAX_CO2_RATE / (1 - POLLUTION_DECAY)


def make_observation_space(num_intersections: int) -> spaces.Box:
    return spaces.Box(0.0, 1.0, (num_intersections * FEATURES_PER_INTERSECTION,), np.float32)


class StateCollector:
    """Call after_step() after every simulated second."""

    def __init__(self, conn, intersections):
        self.conn = conn
        self.intersections = intersections
        self.pollution = np.zeros(len(intersections))
        self.all_lanes = [lane for lane in conn.lane.getIDList() if not lane.startswith(":")]
        self.capacity = np.array([
            [sum(conn.lane.getLength(lane) for lane in item.lanes[a]) / VEHICLE_SPACE_M
             for a in APPROACHES] for item in intersections])
        self._start_interval()
        self._read()

    def _start_interval(self):
        self.samples = 0
        self.co2_sum = np.zeros(len(self.intersections))
        self.totals = np.zeros(4)

    def _read(self):
        """Current vehicles, queue, summed waiting time and CO2 per approach."""
        lane = self.conn.lane

        def table(getter):
            return np.array([[sum(getter(x) for x in item.lanes[a]) for a in APPROACHES]
                             for item in self.intersections], dtype=float)

        self.vehicles = table(lane.getLastStepVehicleNumber)
        self.queue = table(lane.getLastStepHaltingNumber)
        self.waiting = table(lane.getWaitingTime)
        self.co2 = table(lane.getCO2Emission).sum(axis=1)

    def after_step(self):
        self._read()
        self.pollution = self.pollution * POLLUTION_DECAY + self.co2
        self.samples += 1
        self.co2_sum += self.co2
        self.totals += (
            self.waiting.sum() / max(1.0, self.vehicles.sum()),
            self.queue.sum() + len(self.conn.simulation.getPendingVehicles()),
            sum(self.conn.lane.getCO2Emission(x) for x in self.all_lanes),
            self.pollution.max(),
        )

    def finish_interval(self, controller) -> tuple[np.ndarray, TrafficState]:
        """Observation now, and the interval averages used by the reward."""
        samples = max(1, self.samples)
        state = TrafficState(*(float(x) for x in self.totals / samples))
        axis = np.array(controller.axis)
        features = np.column_stack([
            self.vehicles / self.capacity,
            self.queue / self.capacity,
            self.waiting / np.maximum(1.0, self.vehicles) / MAX_WAIT_S,
            self.co2_sum / samples / MAX_CO2_RATE,
            self.pollution / MAX_POLLUTION,
            axis == 0,
            axis == 1,
            controller.in_yellow,
            np.array(controller.green_seconds) / MAX_GREEN_SECONDS,
        ])
        self._start_interval()
        return np.clip(features, 0.0, 1.0).astype(np.float32).ravel(), state
