"""Checks that do not need SUMO."""
import numpy as np
import pytest

from action_space import EXTEND, sanitize_actions
from model_loader import Policy
from reward_function import NORM, RewardWeights, TrafficState, compute_reward


def test_out_of_range_actions_become_extend():
    actions, invalid = sanitize_actions([0, 1, 7, -1], 4)
    assert actions.tolist() == [0, 1, EXTEND, EXTEND] and invalid == 2


@pytest.mark.parametrize("bad, error", [([0, 1], ValueError), ([0.5, 1.0, 0.0, 2.0], TypeError)])
def test_malformed_actions_are_rejected(bad, error):
    with pytest.raises(error):
        sanitize_actions(bad, 4)


def test_reward_is_minus_one_at_fixed_time_level():
    reward, terms = compute_reward(NORM)
    assert reward == pytest.approx(-1.0) and set(terms) == set(RewardWeights().__dict__)


@pytest.mark.parametrize("field", list(NORM.__dict__))
def test_every_objective_lowers_the_reward(field):
    worse = TrafficState(**{**NORM.__dict__, field: getattr(NORM, field) * 2})
    assert compute_reward(worse)[0] < compute_reward(NORM)[0]


def test_negative_weight_is_rejected():
    with pytest.raises(ValueError):
        RewardWeights(co2_rate=-1)


def test_policy_save_load_and_input_checks(tmp_path):
    rng = np.random.default_rng(0)
    policy = Policy([(rng.normal(size=(8, 72)), np.zeros(8)), (rng.normal(size=(12, 8)), np.zeros(12))])
    policy.save(tmp_path)
    observation = rng.random(72)
    assert (Policy.load(tmp_path)(observation) == policy(observation)).all()
    with pytest.raises(ValueError):
        policy(np.zeros(5))
    with pytest.raises(ValueError):
        policy(np.full(72, np.nan))
