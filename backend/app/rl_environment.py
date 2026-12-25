from __future__ import annotations

# Gym-style adapter: converts the deterministic city state into RL observations.

from typing import Final

import numpy as np

# Rewards balance throughput against wait time and modeled carbon intensity.

from .simulation import CitySimulation


class EcoTwinEnv:
    """Single-agent RL adapter for the deterministic EcoTwin city simulation.

    Actions select a traffic-light phase; observations combine signal phases,
    carbon-cell intensity, and normalized vehicle positions and stopped flags.
    """

    WAIT_WEIGHT: Final = 8.0
    CARBON_WEIGHT: Final = 0.8
    THROUGHPUT_WEIGHT: Final = 0.02
    VEHICLE_OBSERVATION_COUNT: Final = 24

    def __init__(self, seed: int = 42, max_step: int = 1000):
        self.simulation = CitySimulation(seed=seed, max_step=max_step)
        self.action_space = len(self.simulation.intersections) * 4
        self.observation_size = (
            len(self.simulation.intersections)
            + len(self.simulation.intersections)
            + self.VEHICLE_OBSERVATION_COUNT * 3
        )

    def reset(self) -> np.ndarray:
        state = self.simulation.reset()
        return self._observation(state)

    def step(self, action: int) -> tuple[np.ndarray, float, bool, dict]:
        if not isinstance(action, (int, np.integer)):
            raise TypeError("action must be an integer")
        action = int(action)
        if action < 0 or action >= self.action_space:
            raise ValueError(
                f"action must be between 0 and {self.action_space - 1}"
            )
        state = self.simulation.step(action)
        reward = self._reward(state)
        observation = self._observation(state)
        done = bool(state["done"])
        return observation, reward, done, state

    def _observation(self, state: dict) -> np.ndarray:
        phases = [intersection["phase"] for intersection in state["intersections"]]
        carbon = [cell["intensity"] for cell in state["carbon_cells"]]
        vehicles = []
        for vehicle in state["vehicles"][:self.VEHICLE_OBSERVATION_COUNT]:
            vehicles.extend([vehicle["x"], vehicle["y"], 1.0 if vehicle["stopped"] else 0.0])
        while len(vehicles) < self.VEHICLE_OBSERVATION_COUNT * 3:
            vehicles.extend([0.0, 0.0, 0.0])
        values = phases + carbon + vehicles
        if len(values) != self.observation_size:
            raise RuntimeError(
                f"invalid observation size: expected {self.observation_size}, got {len(values)}"
            )
        return np.asarray(values, dtype=np.float32)

    def _reward(self, state: dict) -> float:
        wait_cost = state["metrics"]["last_step_wait"] * self.WAIT_WEIGHT
        carbon_cost = sum(cell["intensity"] for cell in state["carbon_cells"]) * self.CARBON_WEIGHT
        throughput_bonus = state["metrics"]["active_vehicles"] * self.THROUGHPUT_WEIGHT
        return float(throughput_bonus - wait_cost - carbon_cost)
