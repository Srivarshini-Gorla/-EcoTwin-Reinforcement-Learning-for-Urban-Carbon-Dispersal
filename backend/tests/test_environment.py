from app.rl_environment import EcoTwinEnv
from app.simulation import CitySimulation
import numpy as np
import pytest

# Environment coverage: verify observations, rewards, actions, and episode boundaries.
# These seeded checks detect changes that would break deterministic reinforcement-learning behavior.


def test_environment_reset_and_step():
    environment = EcoTwinEnv(seed=7)
    observation = environment.reset()
    assert observation.shape[0] == environment.observation_size

    next_observation, reward, done, state = environment.step(0)
    assert next_observation.shape[0] == environment.observation_size
    assert isinstance(reward, float)
    assert done is False
    assert state["step"] == 1
    metrics = state["metrics"]
    assert metrics["active_vehicles"] + metrics["stopped_vehicles"] == len(state["vehicles"])
    assert metrics["throughput"] == metrics["active_vehicles"] / len(state["vehicles"])


def test_environment_accepts_numpy_integer_actions():
    environment = EcoTwinEnv(seed=7)
    environment.reset()

    observation, _, done, state = environment.step(np.int64(1))

    assert observation.dtype == np.float32
    assert done is False
    assert state["step"] == 1


def test_environment_rejects_invalid_actions():
    environment = EcoTwinEnv(seed=7)
    with pytest.raises(ValueError):
        environment.step(-1)
    with pytest.raises(ValueError):
        environment.step(environment.action_space)


def test_environment_done_at_configured_limit():
    environment = EcoTwinEnv(seed=3, max_step=2)
    environment.reset()
    _, _, done, _ = environment.step(0)
    assert done is False
    _, _, done, state = environment.step(0)
    assert done is True
    assert state["step"] == 2


def test_simulation_reset_is_deterministic_and_validates_actions():
    first = CitySimulation(seed=11)
    first_snapshot = first.reset()
    first_step = first.step(4)

    second = CitySimulation(seed=11)
    second.reset()
    second_step = second.step(4)

    assert first_snapshot["step"] == 0
    assert first_step["vehicles"] == second_step["vehicles"]
    with pytest.raises(ValueError):
        first.step(first.action_space if hasattr(first, "action_space") else 36)


def test_simulation_reports_a_balanced_vehicle_type_mix():
    state = CitySimulation(seed=11).reset()

    type_counts = {
        vehicle_type: sum(vehicle["type"] == vehicle_type for vehicle in state["vehicles"])
        for vehicle_type in ("car", "bus", "truck", "taxi")
    }

    assert type_counts == {"car": 6, "bus": 6, "truck": 6, "taxi": 6}
