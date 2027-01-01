"""Inference interface for the trained agent. Needs numpy and gymnasium, not Ray or Torch.

Live control, for the simulation loop (conn is the running traci module):

    agent = SignalAgent(traci)          # once, right after SUMO has started
    while running:
        agent.before_step()             # decides and sets the signals
        traci.simulationStep()
        agent.after_step()              # reads the new traffic state

Or only the decision:

    policy = Policy.load()
    actions = policy(observation)       # one action per intersection
"""
import json
from pathlib import Path

import numpy as np

from action_space import ACTION_NAMES, SignalController, find_intersections
from config import BEST_DIR, DECISION_SECONDS
from observation import StateCollector


class Policy:
    """The PPO policy network (tanh MLP) evaluated with numpy."""

    def __init__(self, layers):
        self.layers = [(np.asarray(w), np.asarray(b)) for w, b in layers]

    @property
    def observation_size(self) -> int:
        return self.layers[0][0].shape[1]

    def logits(self, observation) -> np.ndarray:
        x = np.asarray(observation, dtype=np.float32)
        if x.shape != (self.observation_size,):
            raise ValueError(f"Expected observation of size {self.observation_size}, got {x.shape}")
        if not np.isfinite(x).all():
            raise ValueError("Observation contains NaN or infinity")
        for weight, bias in self.layers[:-1]:
            x = np.tanh(weight @ x + bias)
        weight, bias = self.layers[-1]
        return weight @ x + bias

    def __call__(self, observation) -> np.ndarray:
        """Most likely action for every intersection."""
        return self.logits(observation).reshape(-1, len(ACTION_NAMES)).argmax(axis=1)

    def save(self, folder) -> None:
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        arrays = {}
        for i, (weight, bias) in enumerate(self.layers):
            arrays[f"w{i}"], arrays[f"b{i}"] = weight, bias
        np.savez(folder / "policy.npz", **arrays)

    @classmethod
    def load(cls, folder=BEST_DIR) -> "Policy":
        path = Path(folder) / "policy.npz"
        if not path.is_file():
            raise FileNotFoundError(f"No trained policy at {path}. Run train_ppo.py first.")
        with np.load(path, allow_pickle=False) as data:
            return cls([(data[f"w{i}"], data[f"b{i}"]) for i in range(len(data.files) // 2)])


def load_model_info(folder=BEST_DIR) -> dict:
    """Training configuration and validation results of a saved model."""
    return json.loads((Path(folder) / "model_info.json").read_text(encoding="utf-8"))


class SignalAgent:
    """Controls the signals of a running simulation with the trained policy.

    Assumes 1 s simulation steps, and must be the only code changing the phases
    of the controlled intersections. Other signals are left alone.
    """

    def __init__(self, conn, policy: Policy | None = None):
        if conn.simulation.getDeltaT() != 1.0:
            raise ValueError("The agent was trained with a step length of 1 s")
        self.policy = policy or Policy.load()
        self.intersections = find_intersections(conn)
        self.controller = SignalController(conn, self.intersections)
        self.controller.take_control()
        self.collector = StateCollector(conn, self.intersections)
        self.steps = 0
        self.last_actions = {}

    def before_step(self) -> dict:
        """Call before simulationStep(). Returns the latest {intersection: action name}."""
        if self.steps % DECISION_SECONDS == 0:
            observation, _ = self.collector.finish_interval(self.controller)
            actions = self.policy(observation)
            self.controller.apply(actions)
            self.last_actions = {item.id: ACTION_NAMES[a]
                                 for item, a in zip(self.intersections, actions)}
        self.controller.before_step()
        self.steps += 1
        return self.last_actions

    def after_step(self) -> None:
        """Call after simulationStep()."""
        self.collector.after_step()
