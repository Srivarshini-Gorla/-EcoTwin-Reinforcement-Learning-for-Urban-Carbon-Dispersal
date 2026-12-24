import csv
import json
import os
import sys

import traci
from sumo_controller import SumoController

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "..", "results", "baseline")
os.makedirs(OUT_DIR, exist_ok=True)

GREEN = float(sys.argv[1]) if len(sys.argv) > 1 else 30.0
YELLOW = 3.0
STEPS = 590  # config ends at 600 s; stay just under it


def apply_fixed_time(green, yellow):
    """Give every traffic light fixed phase durations (no adaptive logic)."""
    for tl in traci.trafficlight.getIDList():
        logic = traci.trafficlight.getAllProgramLogics(tl)[0]
        for ph in logic.phases:
            s = ph.state.lower()
            d = yellow if ("y" in s or "g" not in s) else green
            ph.duration = d
            ph.minDur = d
            ph.maxDur = d
        traci.trafficlight.setProgramLogic(tl, logic)
        traci.trafficlight.setPhase(tl, 0)


sim = SumoController(gui=False)
sim.start()
apply_fixed_time(GREEN, YELLOW)
print(f"Fixed-time program applied: green={GREEN}s, yellow={YELLOW}s on",
      list(traci.trafficlight.getIDList()))

depart = {}
travel_times = []
rows = []
teleports = 0
co2_total_mg = 0.0

for i in range(STEPS):
    sim.step()
    t = traci.simulation.getTime()

    for v in traci.simulation.getDepartedIDList():
        depart[v] = t
    for v in traci.simulation.getArrivedIDList():
        if v in depart:
            travel_times.append(t - depart.pop(v))
    teleports += traci.simulation.getStartingTeleportNumber()

    ids = traci.vehicle.getIDList()
    n = len(ids)
    avg_wait = sum(traci.vehicle.getWaitingTime(v) for v in ids) / n if n else 0.0
    avg_speed = sum(traci.vehicle.getSpeed(v) for v in ids) / n if n else 0.0
    co2_mg = sum(traci.vehicle.getCO2Emission(v) for v in ids)
    co2_total_mg += co2_mg
    queue = sim.get_total_queue()

    rows.append([t, n, round(avg_wait, 3), round(avg_speed, 3), queue, round(co2_mg, 2)])

    if i % 100 == 0:
        print(f"Step {i}: vehicles={n} avg_wait={avg_wait:.2f}s queue={queue}")

sim.close()

waits = [r[2] for r in rows if r[1] > 0]
queues = [r[4] for r in rows]
summary = {
    "mode": "fixed_time",
    "green_s": GREEN,
    "yellow_s": YELLOW,
    "steps": STEPS,
    "avg_waiting_time_s": round(sum(waits) / len(waits), 3) if waits else 0.0,
    "avg_queue_length": round(sum(queues) / len(queues), 3) if queues else 0.0,
    "total_co2_g": round(co2_total_mg / 1000, 2),
    "avg_travel_time_s": round(sum(travel_times) / len(travel_times), 2) if travel_times else None,
    "vehicles_completed": len(travel_times),
    "teleports": teleports,
}

tag = f"fixed_g{int(GREEN)}"
csv_path = os.path.join(OUT_DIR, f"{tag}_timeseries.csv")
with open(csv_path, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["time", "vehicles", "avg_wait_s", "avg_speed_mps", "queue", "co2_mg_per_s"])
    w.writerows(rows)
with open(os.path.join(OUT_DIR, f"{tag}_summary.json"), "w") as f:
    json.dump(summary, f, indent=2)

print("\n===== Baseline (fixed-time) summary =====")
for k, v in summary.items():
    print(f"{k}: {v}")
print(f"\nSaved results/baseline/{tag}_timeseries.csv and {tag}_summary.json")
print("Day 5 baseline finished successfully")
