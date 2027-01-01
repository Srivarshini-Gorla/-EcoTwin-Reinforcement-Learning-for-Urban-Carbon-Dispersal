"""Gymnasium environment: one PPO agent controls all intersections in SUMO."""
import gymnasium as gym
import numpy as np

import demand
from action_space import (SignalController, apply_fixed_time, find_intersections,
                          make_action_space, sanitize_actions)
from config import DECISION_SECONDS, EPISODE_SECONDS
from metrics import EpisodeMetrics
from observation import StateCollector, make_observation_space
from reward_function import RewardWeights, compute_reward
from sumo_session import SumoSession


class EcoTwinEnv(gym.Env):
    """
    config (all optional):
        scenarios        demand scenarios to sample from (default: training set)
        reward_weights   dict of RewardWeights fields
        episode_seconds  simulated seconds per episode
        track_metrics    collect evaluation metrics (slower)
        gui              show sumo-gui

    reset(options=...):
        scenario         run this demand scenario instead of a random one
        fixed_green      ignore the agent and run fixed-time control with this
                         green time; used for the evaluation baseline
    """

    metadata = {"render_modes": []}

    def __init__(self, config=None):
        config = dict(config or {})
        self.scenarios = list(config.get("scenarios", demand.TRAIN))
        self.weights = RewardWeights(**config.get("reward_weights", {}))
        self.episode_seconds = int(config.get("episode_seconds", EPISODE_SECONDS))
        self.track_metrics = bool(config.get("track_metrics", False))
        self.session = SumoSession(gui=bool(config.get("gui", False)))
        self.metrics = None

        # The layout fixes the size of the spaces, so read it from the network once
        conn = self.session.start(demand.route_files(demand.OFFICIAL))
        self.intersection_ids = [item.id for item in find_intersections(conn)]
        self.session.close()
        self.action_space = make_action_space(len(self.intersection_ids))
        self.observation_space = make_observation_space(len(self.intersection_ids))

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        options = options or {}
        scenario = options.get("scenario") or str(self.np_random.choice(self.scenarios))
        # Random driver behaviour while training, SUMO's default seed for a chosen scenario
        sumo_seed = 23423 if options.get("scenario") else int(self.np_random.integers(1, 2**31 - 1))
        conn = self.session.start(demand.route_files(scenario), seed=sumo_seed)

        self.fixed_green = options.get("fixed_green")
        intersections = find_intersections(conn)
        # Also programs the uncontrolled outer signals, the same way in both modes
        apply_fixed_time(conn, green=self.fixed_green or 30.0)
        self.controller = SignalController(conn, intersections)
        if self.fixed_green is None:
            self.controller.take_control()
        self.collector = StateCollector(conn, intersections)
        self.metrics = EpisodeMetrics(conn) if self.track_metrics else None
        self.elapsed = 0
        self.last_observation, _ = self.collector.finish_interval(self.controller)
        return self.last_observation, {"scenario": scenario}

    def step(self, action):
        if self.session.conn is None:
            raise RuntimeError("No running episode, call reset() first")
        actions, invalid = sanitize_actions(action, len(self.intersection_ids))
        info = {"invalid_actions": invalid}
        try:
            if self.fixed_green is None:
                self.controller.apply(actions)
            for _ in range(min(DECISION_SECONDS, self.episode_seconds - self.elapsed)):
                if self.fixed_green is None:
                    self.controller.before_step()
                self.session.conn.simulationStep()
                self.collector.after_step()
                if self.metrics:
                    self.metrics.after_step()
                self.elapsed += 1
            observation, state = self.collector.finish_interval(self.controller)
        except Exception as exc:
            # SUMO died. End the episode without punishing the agent for it.
            self.session.close()
            info["simulation_error"] = f"{type(exc).__name__}: {exc}"
            return self.last_observation, 0.0, False, True, info

        reward, info["cost_terms"] = compute_reward(state, self.weights)
        info["traffic_state"] = state
        self.last_observation = observation
        # The time limit is not a real end state, so it truncates
        truncated = self.elapsed >= self.episode_seconds
        if truncated:
            if self.metrics:
                info["metrics"] = self.metrics.summary()
            self.session.close()
        return observation, float(reward), False, truncated, info

    def close(self):
        self.session.close()


def run_episode(env: EcoTwinEnv, scenario: str, policy=None, fixed_green=None) -> dict:
    """Run one scenario with a policy (obs -> actions) or with fixed-time control."""
    options = {"scenario": scenario}
    if policy is None:
        options["fixed_green"] = fixed_green or 30.0
    observation, _ = env.reset(options=options)
    idle = np.full(len(env.intersection_ids), 2)
    total, states, done = 0.0, [], False
    while not done:
        actions = idle if policy is None else policy(observation)
        observation, reward, _, done, info = env.step(actions)
        if "simulation_error" in info:
            raise RuntimeError(info["simulation_error"])
        total += reward
        states.append(info["traffic_state"])
    result = {**info.get("metrics", {}), "cumulative_reward": round(total, 3)}
    return {"summary": result, "states": states,
            "timeline": env.metrics.timeline if env.metrics else []}
