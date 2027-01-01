"""Starts and stops SUMO. Uses libsumo (in-process, fast), or TraCI for the GUI."""
import importlib
import os

from config import network_dir


def sumo_home() -> str:
    """SUMO_HOME, falling back to the eclipse-sumo pip package."""
    if not os.environ.get("SUMO_HOME"):
        try:
            os.environ["SUMO_HOME"] = importlib.import_module("sumo").SUMO_HOME
        except ImportError as exc:
            raise RuntimeError("Set SUMO_HOME or 'pip install eclipse-sumo'") from exc
    return os.environ["SUMO_HOME"]


class SumoSession:
    """Owns one SUMO run. `conn` is the traci-compatible API module."""

    def __init__(self, gui: bool = False):
        self.gui = gui
        self.conn = None

    def start(self, route_files, seed: int = 23423):
        """Start a run. 23423 is SUMO's own default seed."""
        self.close()
        home = sumo_home()
        net = network_dir()
        conn = importlib.import_module("traci" if self.gui else "libsumo")
        binary = os.path.join(home, "bin", "sumo-gui" if self.gui else "sumo")
        command = [
            binary,
            "-n", str(net / "network.net.xml"),
            "-r", ",".join(str(path) for path in route_files),
            "-a", str(net / "vtypes.add.xml"),
            "--step-length", "1",
            "--seed", str(seed),
            "--no-step-log", "true",
            "--no-warnings", "true",
        ]
        if self.gui:
            command += ["--start", "--quit-on-end"]
        conn.start(command)
        self.conn = conn
        return conn

    def close(self):
        if self.conn is not None:
            conn, self.conn = self.conn, None
            try:
                conn.close()
            except Exception:
                pass  # SUMO already died; there is nothing left to close
