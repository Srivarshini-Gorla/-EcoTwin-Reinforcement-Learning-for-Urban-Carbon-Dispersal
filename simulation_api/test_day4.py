import json
import os
from collections import Counter

import traci
from sumo_controller import SumoController

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RESULTS_DIR = os.path.join(BASE_DIR, "..", "results")
os.makedirs(RESULTS_DIR, exist_ok=True)

sim = SumoController(gui=False)
sim.start()

teleports = 0
arrived = 0
max_vehicles = 0
stuck_run = 0
max_stuck_run = 0
seen = set()
type_counts = Counter()
wait_sum = 0.0
wait_samples = 0

for i in range(590):
    sim.step()
    teleports += traci.simulation.getStartingTeleportNumber()
    arrived += traci.simulation.getArrivedNumber()
    ids = traci.vehicle.getIDList()
    max_vehicles = max(max_vehicles, len(ids))

    for v in ids:
        if v not in seen:
            seen.add(v)
            type_counts[traci.vehicle.getTypeID(v)] += 1

    if ids and all(traci.vehicle.getSpeed(v) < 0.1 for v in ids):
        stuck_run += 1
        max_stuck_run = max(max_stuck_run, stuck_run)
    else:
        stuck_run = 0

    if ids:
        wait_sum += sum(traci.vehicle.getWaitingTime(v) for v in ids) / len(ids)
        wait_samples += 1

    if i % 100 == 0:
        print(f"Step {i}: vehicles={len(ids)} arrived_so_far={arrived} teleports={teleports}")

report = {
    "vehicles_inserted": len(seen),
    "by_type": dict(type_counts),
    "vehicles_arrived": arrived,
    "max_vehicles_at_once": max_vehicles,
    "teleports": teleports,
    "longest_all_stopped_seconds": max_stuck_run,
    "avg_waiting_time_s": round(wait_sum / wait_samples, 2) if wait_samples else 0.0,
}
with open(os.path.join(RESULTS_DIR, "day4_demand_report.json"), "w") as f:
    json.dump(report, f, indent=2)

sim.close()

print("\n===== Day 4 report =====")
for k, v in report.items():
    print(f"{k}: {v}")

if teleports > 0 or max_stuck_run >= 60:
    print("\nWARNING: possible gridlock. Try: python generate_traffic.py low")
else:
    print("\nNo gridlock detected.")
print("Day 4 test finished successfully")
