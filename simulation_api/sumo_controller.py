import os
import sys
import traci

if "SUMO_HOME" in os.environ:
    sys.path.append(os.path.join(os.environ["SUMO_HOME"], "tools"))
else:
    sys.exit("Please set the SUMO_HOME environment variable")


class SumoController:
    def __init__(self, config_path="sumo_network/simulation.sumocfg", gui=False):
        self.config_path = config_path
        self.gui = gui
        self.running = False

    def start(self):
        binary = "sumo-gui" if self.gui else "sumo"
        traci.start([binary, "-c", self.config_path, "--start", "--quit-on-end"])
        self.running = True

    def step(self):
        traci.simulationStep()

    def get_time(self):
        return traci.simulation.getTime()

    def get_vehicle_ids(self):
        return traci.vehicle.getIDList()

    def get_traffic_light_ids(self):
        return traci.trafficlight.getIDList()

    def close(self):
        if self.running:
            traci.close()
            self.running = False
