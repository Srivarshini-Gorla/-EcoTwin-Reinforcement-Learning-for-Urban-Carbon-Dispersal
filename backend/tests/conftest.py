import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture
def env():
    from rl_environment import EcoTwinEnv
    environment = EcoTwinEnv({"scenarios": ["official"], "track_metrics": True})
    yield environment
    environment.close()
