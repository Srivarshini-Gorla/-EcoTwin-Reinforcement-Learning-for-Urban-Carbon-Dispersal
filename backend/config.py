"""Paths and timing constants shared by the RL modules."""
import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
REPO_DIR = BACKEND_DIR.parent
DATA_DIR = BACKEND_DIR / "data"
CHECKPOINT_DIR = BACKEND_DIR / "checkpoints"
BEST_DIR = CHECKPOINT_DIR / "best"
RESULTS_DIR = REPO_DIR / "results" / "rl"

EPISODE_SECONDS = 590   # same length as Kishore's fixed-time baseline
DECISION_SECONDS = 5    # the agent acts once every 5 simulated seconds
YELLOW_SECONDS = 3
MIN_GREEN_SECONDS = 5
MAX_GREEN_SECONDS = 60  # no approach can be starved for longer than this


def network_dir() -> Path:
    """Folder holding network.net.xml, owned by the simulation module.

    Looks at ECOTWIN_SUMO_DIR, then simulation_api/ in this repo (after the
    branches are merged), then a kishore_core worktree next to the repo.
    """
    candidates = [
        REPO_DIR / "simulation_api" / "sumo_network",
        REPO_DIR.parent / "ecotwin_sim" / "simulation_api" / "sumo_network",
    ]
    override = os.environ.get("ECOTWIN_SUMO_DIR")
    if override:
        candidates = [Path(override)]
    for path in candidates:
        if (path / "network.net.xml").is_file():
            return path
    raise FileNotFoundError(
        "SUMO network not found. Either merge kishore_core, run "
        "'git worktree add --detach ../ecotwin_sim origin/kishore_core', "
        "or set ECOTWIN_SUMO_DIR to the sumo_network folder."
    )
