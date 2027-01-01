"""Checks against the real SUMO network."""
import json

import numpy as np
import pytest
from gymnasium.utils.env_checker import check_env

import demand
from action_space import EXTEND
from config import (BEST_DIR, MAX_GREEN_SECONDS, MIN_GREEN_SECONDS, YELLOW_SECONDS, network_dir)
from model_loader import Policy, SignalAgent
from rl_environment import run_episode
from sumo_session import SumoSession


def test_gymnasium_contract(env):
    check_env(env, skip_render_check=True)


def test_network_layout(env):
    assert env.intersection_ids == ["A0", "A1", "B0", "B1"]


def test_fixed_time_matches_published_baseline(env):
    path = network_dir().parents[1] / "results" / "baseline" / "fixed_g30_summary.json"
    if not path.is_file():
        pytest.skip("baseline results not available")
    published = json.loads(path.read_text())
    ours = run_episode(env, demand.OFFICIAL, fixed_green=30)["summary"]
    for key in ("avg_waiting_time_s", "avg_queue_length", "total_co2_g",
                "avg_travel_time_s", "vehicles_completed", "teleports"):
        assert ours[key] == published[key], key


def phase_runs(env, policy):
    """Play an episode recording (phase, seconds) runs of intersection A0."""
    env.reset(options={"scenario": "official"})
    conn, runs, original = env.session.conn, [], env.metrics.after_step

    def record():
        original()
        phase = conn.trafficlight.getPhase("A0")
        if runs and runs[-1][0] == phase:
            runs[-1][1] += 1
        else:
            runs.append([phase, 1])

    env.metrics.after_step = record
    done = False
    while not done:
        *_, done, _ = env.step(policy())
    return runs


def test_random_actions_stay_safe(env):
    rng = np.random.default_rng(1)
    runs = phase_runs(env, lambda: rng.integers(0, 3, 4))
    assert len(runs) > 10
    for (phase, seconds), (following, _) in zip(runs, runs[1:]):
        assert following == (phase + 1) % 4          # green -> its yellow -> other green
        if phase % 2:
            assert seconds == YELLOW_SECONDS
        else:
            assert MIN_GREEN_SECONDS <= seconds <= MAX_GREEN_SECONDS + 5


def test_extend_forever_is_limited_by_max_green(env):
    runs = phase_runs(env, lambda: np.full(4, EXTEND))
    assert max(seconds for _, seconds in runs) <= MAX_GREEN_SECONDS + 5


def test_same_seed_gives_same_episode(env):
    results = []
    for _ in range(2):
        env.reset(seed=7)
        results.append([env.step(np.array([i % 3] * 4))[1] for i in range(20)])
    assert results[0] == results[1]


def test_simulation_failure_ends_episode(env):
    env.reset(seed=0)
    env.session.conn.close()
    observation, reward, terminated, truncated, info = env.step(np.zeros(4, dtype=int))
    assert truncated and not terminated and reward == 0.0 and "simulation_error" in info
    assert env.observation_space.contains(observation)
    env.reset(seed=0)  # and it recovers


@pytest.mark.skipif(not (BEST_DIR / "policy.npz").is_file(), reason="no trained model")
def test_live_agent_acts_exactly_like_in_training(env):
    """The integration interface must reproduce the environment's own control loop."""
    policy = Policy.load()
    env.reset(options={"scenario": "official"})
    observation, expected = env.last_observation, []
    for _ in range(60):
        expected.append(policy(observation).tolist())
        observation, *_ = env.step(expected[-1])
    env.close()

    session = SumoSession()
    conn = session.start(demand.route_files(demand.OFFICIAL))
    from action_space import ACTION_NAMES, apply_fixed_time
    apply_fixed_time(conn)
    agent, actual = SignalAgent(conn, policy), []
    for second in range(300):
        names = agent.before_step()
        conn.simulationStep()
        agent.after_step()
        if second % 5 == 0:
            actual.append([ACTION_NAMES.index(names[i]) for i in env.intersection_ids])
    session.close()
    assert actual == expected
