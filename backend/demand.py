"""Traffic demand scenarios.

"official" is the demand committed by the simulation module. Any "<level>:<seed>"
scenario is generated with the same randomTrips settings but a different seed, so
the agent can be trained, validated and tested on different traffic.
"""
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from config import DATA_DIR, network_dir
from sumo_session import sumo_home

OFFICIAL = "official"
LEVELS = {"low": (4.0, 40.0), "medium": (2.5, 25.0), "high": (1.5, 15.0)}

TRAIN = [f"{level}:{seed}" for seed in range(1000, 1020) for level in LEVELS]
VALIDATION = [f"{level}:{seed}" for seed in range(5000, 5003) for level in LEVELS]
TEST = [f"{level}:{seed}" for seed in range(9000, 9005) for level in LEVELS]


def route_files(scenario: str) -> list[Path]:
    """Route files for a scenario, generating them on first use."""
    if scenario == OFFICIAL:
        return [network_dir() / f"routes_{kind}.rou.xml" for kind in ("car", "bus")]
    level, _, seed = scenario.partition(":")
    if level not in LEVELS or not seed.isdigit():
        raise ValueError(f"Unknown scenario '{scenario}', expected e.g. 'medium:1000'")
    folder = DATA_DIR / "routes" / f"{level}_{seed}"
    files = []
    for offset, (kind, period) in enumerate(zip(("car", "bus"), LEVELS[level])):
        target = folder / f"{kind}.rou.xml"
        if not target.is_file():
            _generate(target, kind, period, int(seed) * 2 + offset)
        files.append(target)
    return files


def prepare(scenarios) -> None:
    """Generate all demand up front so parallel workers never race on files."""
    sumo_home()  # set the environment before starting threads
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(route_files, scenarios))


def _generate(target: Path, kind: str, period: float, seed: int) -> None:
    net = network_dir()
    target.parent.mkdir(parents=True, exist_ok=True)
    script = os.path.join(sumo_home(), "tools", "randomTrips.py")
    with tempfile.TemporaryDirectory() as tmp:
        routes = Path(tmp) / "routes.rou.xml"
        subprocess.run(
            [sys.executable, script, "-n", str(net / "network.net.xml"),
             "-o", str(Path(tmp) / "trips.trips.xml"), "-r", str(routes),
             "-e", "600", "-p", str(period), "--fringe-factor", "10",
             "--prefix", kind, "--seed", str(seed),
             "--trip-attributes", f'type="{kind}"',
             "--additional-files", str(net / "vtypes.add.xml")],
            cwd=tmp, check=True, capture_output=True, text=True,
        )
        text = routes.read_text(encoding="utf-8")
    # vTypes come from vtypes.add.xml; a second definition would be an error
    text = re.sub(r"<vType\b[^>]*?/>", "", text, flags=re.S)
    text = re.sub(r"<vType\b.*?</vType>", "", text, flags=re.S)
    partial = target.with_suffix(".tmp")
    partial.write_text(text, encoding="utf-8")
    partial.replace(target)
