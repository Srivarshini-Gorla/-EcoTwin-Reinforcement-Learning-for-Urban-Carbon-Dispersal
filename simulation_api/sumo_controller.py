import os
import sys
import traci

if "SUMO_HOME" in os.environ:
    sys.path.append(os.path.join(os.environ["SUMO_HOME"], "tools"))
else:
    sys.exit("Please set the SUMO_HOME environment variable")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG = os.path.join(BASE_DIR, "sumo_network", "simulation.sumocfg")


class SumoController:
    def __init__(self, config_path=DEFAULT_CONFIG, gui=False):
        self.config_path = config_path
        self.gui = gui
        self.running = False

    # ---------- control ----------
    def start(self):
        binary = "sumo-gui" if self.gui else "sumo"
        traci.start([binary, "-c", self.config_path, "--start", "--quit-on-end"])
        self.running = True

    def step(self):
        traci.simulationStep()

    def close(self):
        if self.running:
            traci.close()
            self.running = False

    # ---------- basic info ----------
    def get_time(self):
        return traci.simulation.getTime()

    def get_vehicle_ids(self):
        return traci.vehicle.getIDList()

    def get_traffic_light_ids(self):
        return traci.trafficlight.getIDList()

    # ---------- Day 2: vehicle data ----------
    def get_vehicle_data(self):
        """List of dicts: id, x, y, speed (m/s), waiting_time (s), co2 (mg/s)."""
        vehicles = []
        for vid in traci.vehicle.getIDList():
            x, y = traci.vehicle.getPosition(vid)
            vehicles.append({
                "id": vid,
                "x": round(x, 2),
                "y": round(y, 2),
                "speed": round(traci.vehicle.getSpeed(vid), 2),
                "waiting_time": round(traci.vehicle.getWaitingTime(vid), 2),
                "co2": round(traci.vehicle.getCO2Emission(vid), 2),
            })
        return vehicles

    # ---------- Day 2: lane / queue data ----------
    def get_lane_queues(self):
        """Dict lane_id -> {halting, vehicles}. Internal junction lanes are skipped."""
        lanes = {}
        for lane_id in traci.lane.getIDList():
            if lane_id.startswith(":"):
                continue
            lanes[lane_id] = {
                "halting": traci.lane.getLastStepHaltingNumber(lane_id),
                "vehicles": traci.lane.getLastStepVehicleNumber(lane_id),
            }
        return lanes

    def get_total_queue(self):
        return sum(v["halting"] for v in self.get_lane_queues().values())

    # ---------- Day 2: traffic light data ----------
    def get_traffic_light_states(self):
        """Dict tl_id -> {state, phase}. state is a string like 'GGrrGGrr'."""
        states = {}
        for tl in traci.trafficlight.getIDList():
            states[tl] = {
                "state": traci.trafficlight.getRedYellowGreenState(tl),
                "phase": traci.trafficlight.getPhase(tl),
            }
        return states

    # ---------- Day 2: summary ----------
    def get_summary(self):
        vehicles = self.get_vehicle_data()
        n = len(vehicles)
        return {
            "time": self.get_time(),
            "vehicle_count": n,
            "average_speed": round(sum(v["speed"] for v in vehicles) / n, 2) if n else 0.0,
            "average_wait_time": round(sum(v["waiting_time"] for v in vehicles) / n, 2) if n else 0.0,
            "total_queue": self.get_total_queue(),
            "co2_now_mg_per_s": round(sum(v["co2"] for v in vehicles), 2),
        }
