import json
import os

from sumo_controller import SumoController
import signal_data as sd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RESULTS_DIR = os.path.join(BASE_DIR, "..", "results")
os.makedirs(RESULTS_DIR, exist_ok=True)

sim = SumoController(gui=False)
sim.start()

info = sd.get_intersection_info()
tl_ids = list(info.keys())
if not tl_ids:
    sim.close()
    raise SystemExit('No traffic lights found in the network - regenerate it')
print("Intersections:", tl_ids)
for tl, d in info.items():
    print(f"\n{tl}: pos=({d['x']}, {d['y']}) phases={d['num_phases']} program={d['program']}")
    print("  phase states   :", d["phase_states"])
    print("  phase durations:", d["phase_durations"])
    print("  controlled lanes:", len(d["controlled_lanes"]))

last_metrics = {}
for i in range(300):
    sim.step()

    if i == 100:
        tl = tl_ids[0]
        before = info[tl]["current_phase"]
        target = 0 if before != 0 else min(2, info[tl]["num_phases"] - 1)
        sd.set_phase(tl, target)
        print(f"\n>>> Step {i}: forced {tl} to phase {target} (was {before})")

    if i % 50 == 0:
        last_metrics = sd.get_intersection_metrics()
        print(f"\n--- Step {i} (time {sim.get_time()}s) ---")
        for tl, m in last_metrics.items():
            print(f"  {tl}: {m}")

snapshot = {"intersections": info, "last_metrics": last_metrics}
with open(os.path.join(RESULTS_DIR, "day3_intersections.json"), "w") as f:
    json.dump(snapshot, f, indent=2)

sim.close()
print("\nSaved results/day3_intersections.json")
print("Day 3 test finished successfully")

