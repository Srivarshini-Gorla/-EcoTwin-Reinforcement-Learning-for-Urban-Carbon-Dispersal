import csv
import json
import os

import traci


class EmissionCollector:
    """Collects per-vehicle CO2 (SUMO reports mg/s) and accumulates totals in grams."""

    def __init__(self):
        self.step_length = 1.0
        self.vehicle_total_mg = {}   # vehicle id -> cumulative mg
        self.vehicle_type = {}       # vehicle id -> type id
        self.type_total_mg = {}      # type id -> cumulative mg
        self.total_mg = 0.0
        self.history = []            # one row per simulation step

    def start(self):
        self.step_length = traci.simulation.getDeltaT()

    def update(self):
        """Call once after every sim.step()."""
        t = traci.simulation.getTime()
        ids = traci.vehicle.getIDList()
        rate_now = {}    # type id -> mg/s this step
        total_rate = 0.0

        for vid in ids:
            if vid not in self.vehicle_type:
                self.vehicle_type[vid] = traci.vehicle.getTypeID(vid)
                self.vehicle_total_mg[vid] = 0.0
            vtype = self.vehicle_type[vid]
            rate = traci.vehicle.getCO2Emission(vid)  # mg/s over the last step
            emitted = rate * self.step_length

            self.vehicle_total_mg[vid] += emitted
            self.type_total_mg[vtype] = self.type_total_mg.get(vtype, 0.0) + emitted
            self.total_mg += emitted
            rate_now[vtype] = rate_now.get(vtype, 0.0) + rate
            total_rate += rate

        self.history.append({
            "time": t,
            "vehicles": len(ids),
            "co2_mg_per_s": round(total_rate, 2),
            "car_mg_per_s": round(rate_now.get("car", 0.0), 2),
            "bus_mg_per_s": round(rate_now.get("bus", 0.0), 2),
            "cumulative_g": round(self.total_mg / 1000.0, 3),
        })
        return total_rate

    def summary(self):
        n_by_type = {}
        for vtype in self.vehicle_type.values():
            n_by_type[vtype] = n_by_type.get(vtype, 0) + 1
        by_type = {}
        for vtype, mg in self.type_total_mg.items():
            n = n_by_type.get(vtype, 0)
            by_type[vtype] = {
                "vehicles": n,
                "total_co2_g": round(mg / 1000.0, 2),
                "avg_co2_g_per_vehicle": round(mg / 1000.0 / n, 2) if n else 0.0,
            }
        return {
            "total_co2_g": round(self.total_mg / 1000.0, 2),
            "vehicles_seen": len(self.vehicle_type),
            "by_type": by_type,
        }

    def top_emitters(self, n=5):
        ranked = sorted(self.vehicle_total_mg.items(), key=lambda kv: kv[1], reverse=True)
        return [(vid, self.vehicle_type[vid], round(mg / 1000.0, 2)) for vid, mg in ranked[:n]]

    def save(self, out_dir, tag="emissions"):
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, f"{tag}_timeseries.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(self.history[0].keys()))
            w.writeheader()
            w.writerows(self.history)
        with open(os.path.join(out_dir, f"{tag}_per_vehicle.csv"), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["vehicle_id", "type", "total_co2_g"])
            for vid, mg in sorted(self.vehicle_total_mg.items()):
                w.writerow([vid, self.vehicle_type[vid], round(mg / 1000.0, 3)])
        with open(os.path.join(out_dir, f"{tag}_summary.json"), "w") as f:
            json.dump(self.summary(), f, indent=2)
