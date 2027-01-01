"""Evaluation metrics, defined as in the simulation module's baseline_run.py."""


class EpisodeMetrics:
    """Call after_step() after every simulated second, then summary()."""

    def __init__(self, conn):
        self.conn = conn
        self.lanes = [lane for lane in conn.lane.getIDList() if not lane.startswith(":")]
        self.departed = {}
        self.travel_times = []
        self.waits, self.queues = [], []
        self.co2_mg = 0.0
        self.teleports = 0
        self.timeline = []

    def after_step(self):
        sim, vehicle = self.conn.simulation, self.conn.vehicle
        now = sim.getTime()
        for vid in sim.getDepartedIDList():
            self.departed[vid] = now
        for vid in sim.getArrivedIDList():
            if vid in self.departed:
                self.travel_times.append(now - self.departed.pop(vid))
        self.teleports += sim.getStartingTeleportNumber()
        ids = vehicle.getIDList()
        wait = sum(vehicle.getWaitingTime(v) for v in ids) / len(ids) if ids else 0.0
        queue = sum(self.conn.lane.getLastStepHaltingNumber(x) for x in self.lanes)
        if ids:
            self.waits.append(wait)
        self.queues.append(queue)
        self.co2_mg += sum(vehicle.getCO2Emission(v) for v in ids)
        self.timeline.append((now, len(ids), wait, queue, self.co2_mg / 1000))

    def summary(self) -> dict:
        def mean(values):
            return sum(values) / len(values) if values else 0.0

        return {
            "avg_waiting_time_s": round(mean(self.waits), 3),
            "avg_queue_length": round(mean(self.queues), 3),
            "total_co2_g": round(self.co2_mg / 1000, 2),
            "avg_travel_time_s": round(mean(self.travel_times), 2),
            "vehicles_completed": len(self.travel_times),
            "vehicles_unfinished": len(self.departed)
            + len(self.conn.simulation.getPendingVehicles()),
            "teleports": self.teleports,
        }
