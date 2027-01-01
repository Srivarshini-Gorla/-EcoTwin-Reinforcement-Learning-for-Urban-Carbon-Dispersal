"""Action space and safe execution of actions on the SUMO signals.

One action per intersection:
    0  NS_GREEN  north-south green (switches if east-west is green)
    1  EW_GREEN  east-west green (switches if north-south is green)
    2  EXTEND    keep whichever green is showing

The agent never sets raw signal states. SignalController inserts the yellow phase
and enforces minimum and maximum green times, so no action can be unsafe.
"""
from dataclasses import dataclass

import numpy as np
from gymnasium import spaces

from config import MAX_GREEN_SECONDS, MIN_GREEN_SECONDS, YELLOW_SECONDS

NS_GREEN, EW_GREEN, EXTEND = 0, 1, 2
ACTION_NAMES = ("NS_GREEN", "EW_GREEN", "EXTEND")
APPROACHES = ("N", "E", "S", "W")
HOLD_SECONDS = 100_000  # long enough that SUMO never advances a phase by itself


def make_action_space(num_intersections: int) -> spaces.MultiDiscrete:
    return spaces.MultiDiscrete([len(ACTION_NAMES)] * num_intersections)


def sanitize_actions(actions, num_intersections: int):
    """Return (valid actions, number replaced). Out-of-range values become EXTEND."""
    values = np.asarray(actions)
    if values.shape != (num_intersections,):
        raise ValueError(f"Expected {num_intersections} actions, got shape {values.shape}")
    if not np.issubdtype(values.dtype, np.integer):
        raise TypeError(f"Actions must be integers, got {values.dtype}")
    bad = (values < 0) | (values >= len(ACTION_NAMES))
    return np.where(bad, EXTEND, values), int(bad.sum())


@dataclass(frozen=True)
class Intersection:
    """Static layout of one controllable intersection."""
    id: str
    lanes: dict          # approach ("N", "E", "S", "W") -> incoming lane ids
    green_phase: tuple   # SUMO phase index for (NS_GREEN, EW_GREEN)
    yellow_phase: tuple  # SUMO phase index of the yellow that follows each green


def _approach(conn, lane: str) -> str:
    (x1, y1), (x2, y2) = conn.lane.getShape(lane)[-2:]
    dx, dy = x2 - x1, y2 - y1
    if abs(dy) > abs(dx):
        return "N" if dy < 0 else "S"
    return "E" if dx < 0 else "W"


def find_intersections(conn) -> list[Intersection]:
    """Real intersections, sorted by id.

    The network also has single-lane signals on the outer road ends (top0,
    left1, ...). Those have no conflicting traffic and are not controlled.
    """
    found = []
    for tl in sorted(conn.trafficlight.getIDList()):
        controlled = conn.trafficlight.getControlledLanes(tl)
        lanes = {name: [] for name in APPROACHES}
        for lane in dict.fromkeys(controlled):
            lanes[_approach(conn, lane)].append(lane)
        if not all(lanes.values()):
            continue
        phases = conn.trafficlight.getAllProgramLogics(tl)[0].phases
        green, yellow = {}, {}
        for index, phase in enumerate(phases):
            if "y" in phase.state.lower() or "G" not in phase.state:
                continue
            axes = {"NS" if _approach(conn, lane) in "NS" else "EW"
                    for lane, light in zip(controlled, phase.state) if light == "G"}
            if len(axes) == 1:
                axis = NS_GREEN if axes == {"NS"} else EW_GREEN
                green[axis] = index
                yellow[axis] = (index + 1) % len(phases)
        if set(green) != {NS_GREEN, EW_GREEN} or any(
                "y" not in phases[index].state.lower() for index in yellow.values()):
            raise RuntimeError(f"Signal program of {tl} is not green/yellow NS + EW")
        found.append(Intersection(tl, lanes, (green[0], green[1]), (yellow[0], yellow[1])))
    if not found:
        raise RuntimeError("No controllable intersections in the SUMO network")
    return found


class SignalController:
    """Turns actions into phases. Call before_step() once per simulated second."""

    def __init__(self, conn, intersections):
        self.conn = conn
        self.intersections = intersections
        n = len(intersections)
        self.axis = [NS_GREEN] * n       # green showing, or coming after the yellow
        self.green_seconds = [0] * n
        self.yellow_left = [0] * n
        self.in_yellow = [False] * n

    def take_control(self) -> None:
        """Stop the signals' own program and start with north-south green."""
        for item in self.intersections:
            self._set_phase(item.id, item.green_phase[NS_GREEN])

    def apply(self, actions) -> None:
        """Apply already sanitized actions."""
        for i, action in enumerate(actions):
            if self.in_yellow[i] or self.green_seconds[i] < MIN_GREEN_SECONDS:
                continue
            wants_switch = action != EXTEND and action != self.axis[i]
            if wants_switch or self.green_seconds[i] >= MAX_GREEN_SECONDS:
                item = self.intersections[i]
                self._set_phase(item.id, item.yellow_phase[self.axis[i]])
                self.axis[i] = 1 - self.axis[i]
                self.in_yellow[i] = True
                self.yellow_left[i] = YELLOW_SECONDS

    def before_step(self) -> None:
        for i, item in enumerate(self.intersections):
            if self.in_yellow[i] and self.yellow_left[i] == 0:
                self._set_phase(item.id, item.green_phase[self.axis[i]])
                self.in_yellow[i] = False
                self.green_seconds[i] = 0
            if self.in_yellow[i]:
                self.yellow_left[i] -= 1
            else:
                self.green_seconds[i] += 1

    def _set_phase(self, tl: str, phase: int) -> None:
        self.conn.trafficlight.setPhase(tl, phase)
        self.conn.trafficlight.setPhaseDuration(tl, HOLD_SECONDS)


def apply_fixed_time(conn, green: float = 30.0, yellow: float = 3.0) -> None:
    """Fixed-time program, identical to the simulation module's baseline."""
    for tl in conn.trafficlight.getIDList():
        logic = conn.trafficlight.getAllProgramLogics(tl)[0]
        phases = [
            conn.trafficlight.Phase(duration, phase.state, duration, duration)
            for phase in logic.phases
            for duration in [yellow if "y" in phase.state.lower()
                             or "g" not in phase.state.lower() else green]
        ]
        conn.trafficlight.setProgramLogic(
            tl, conn.trafficlight.Logic(logic.programID, logic.type, 0, phases))
        conn.trafficlight.setPhase(tl, 0)
