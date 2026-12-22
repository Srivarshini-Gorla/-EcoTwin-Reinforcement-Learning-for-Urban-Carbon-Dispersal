import traci


def _unique_lanes(tl_id):
    """Lanes controlled by a traffic light, without duplicates."""
    return list(dict.fromkeys(traci.trafficlight.getControlledLanes(tl_id)))


def get_intersection_info():
    """Static + current info for every traffic-light intersection."""
    now = traci.simulation.getTime()
    info = {}
    for tl in traci.trafficlight.getIDList():
        logic = traci.trafficlight.getAllProgramLogics(tl)[0]
        try:
            x, y = traci.junction.getPosition(tl)
        except traci.TraCIException:
            x, y = None, None
        info[tl] = {
            "x": round(x, 2) if x is not None else None,
            "y": round(y, 2) if y is not None else None,
            "program": traci.trafficlight.getProgram(tl),
            "num_phases": len(logic.phases),
            "phase_states": [p.state for p in logic.phases],
            "phase_durations": [p.duration for p in logic.phases],
            "current_phase": traci.trafficlight.getPhase(tl),
            "time_to_switch": round(traci.trafficlight.getNextSwitch(tl) - now, 1),
            "controlled_lanes": _unique_lanes(tl),
        }
    return info


def get_intersection_metrics():
    """Queue, vehicles, waiting time and CO2 summed over each intersection's lanes."""
    metrics = {}
    for tl in traci.trafficlight.getIDList():
        lanes = _unique_lanes(tl)
        metrics[tl] = {
            "halting": sum(traci.lane.getLastStepHaltingNumber(l) for l in lanes),
            "vehicles": sum(traci.lane.getLastStepVehicleNumber(l) for l in lanes),
            "waiting_time": round(sum(traci.lane.getWaitingTime(l) for l in lanes), 2),
            "co2_mg_per_s": round(sum(traci.lane.getCO2Emission(l) for l in lanes), 2),
            "phase": traci.trafficlight.getPhase(tl),
        }
    return metrics


def set_phase(tl_id, phase_index):
    """Force a traffic light into a given phase (used later by the RL agent)."""
    logic = traci.trafficlight.getAllProgramLogics(tl_id)[0]
    if not 0 <= phase_index < len(logic.phases):
        raise ValueError(f"Phase {phase_index} invalid for {tl_id} (0..{len(logic.phases) - 1})")
    traci.trafficlight.setPhase(tl_id, phase_index)


def set_phase_duration(tl_id, seconds):
    """Change how long the current phase lasts (seconds from now)."""
    traci.trafficlight.setPhaseDuration(tl_id, seconds)
