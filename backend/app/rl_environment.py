from __future__ import annotations

from typing import Tuple

import numpy as np

from .simulation import CitySimulation


class EcoTwinEnv:
    """Gym-compatible single-agent interface for the EcoTwin simulation."""

    def __init__(self, seed: int = 42):
        self.simulation = CitySimulation(seed=seed)
        self.action_space = 36
        self.observation_size = 9 * 2 + 24 * 3

    def reset(self) -> np.ndarray:
        state = self.simulation.reset()
        return self._observation(state)

    def step(self, action: int) -> Tuple[np.ndarray, float, bool, dict]:
        state = self.simulation.step(action)
        reward = self._reward(state)
        observation = self._observation(state)
        done = state["step"] >= 1000
        return observation, reward, done, state

    def _observation(self, state: dict) -> np.ndarray:
        phases = [intersection["phase"] for intersection in state["intersections"]]
        carbon = [cell["intensity"] for cell in state["carbon_cells"]]
        vehicles = []
        for vehicle in state["vehicles"][:24]:
            vehicles.extend([vehicle["x"], vehicle["y"], 1.0 if vehicle["stopped"] else 0.0])
        values = phases + carbon + vehicles
        return np.asarray(values, dtype=np.float32)

    def _reward(self, state: dict) -> float:
        wait_cost = state["metrics"]["average_wait"] * 8.0
        carbon_cost = sum(cell["intensity"] for cell in state["carbon_cells"]) * 0.8
        throughput_bonus = state["metrics"]["active_vehicles"] * 0.02
        return float(throughput_bonus - wait_cost - carbon_cost)
