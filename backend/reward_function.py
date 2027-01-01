"""Multi-objective reward.

    R = -(w1*W + w2*Q + w3*E + w4*P)

W  mean waiting time per vehicle on the intersection approaches (s)
Q  stopped vehicles, plus vehicles that could not enter the full network
E  CO2 emission rate of the whole road network (mg/s)
P  pollution accumulated around the worst intersection (mg, decaying)

Each term is divided by its average under fixed-time control, so every term is
about 1.0 for the baseline and the weights are directly comparable.
"""
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class TrafficState:
    """Averages over one decision interval."""
    waiting_time: float
    queue_length: float
    co2_rate: float
    pollution: float


# Fixed-time (30 s green) averages on the training demand.
# Recompute with: python evaluate_model.py --calibrate
NORM = TrafficState(waiting_time=3.73, queue_length=14.39,
                    co2_rate=109_757.0, pollution=1_255_489.0)


@dataclass(frozen=True)
class RewardWeights:
    waiting_time: float = 0.3
    queue_length: float = 0.3
    co2_rate: float = 0.3
    pollution: float = 0.1

    def __post_init__(self):
        if min(asdict(self).values()) < 0 or sum(asdict(self).values()) <= 0:
            raise ValueError("Reward weights must be non-negative and not all zero")


def compute_reward(state: TrafficState, weights: RewardWeights = RewardWeights()):
    """Return (reward, weighted cost of each term)."""
    terms = {
        name: weight * getattr(state, name) / getattr(NORM, name)
        for name, weight in asdict(weights).items()
    }
    return -sum(terms.values()), terms
