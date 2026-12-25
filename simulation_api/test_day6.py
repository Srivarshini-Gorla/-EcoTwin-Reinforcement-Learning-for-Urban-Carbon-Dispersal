import os
import sys

from sumo_controller import SumoController
from emission_collector import EmissionCollector

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "..", "results", "emissions")

sim = SumoController(gui=False)
sim.start()
collector = EmissionCollector()
collector.start()

for i in range(590):
    sim.step()
    rate = collector.update()
    if i % 100 == 0:
        print(f"Step {i}: vehicles={collector.history[-1]['vehicles']} "
              f"CO2 now={rate / 1000:.2f} g/s cumulative={collector.history[-1]['cumulative_g']} g")

sim.close()
collector.save(OUT_DIR, tag="day6")

s = collector.summary()
print("\n===== Day 6 emission summary =====")
print("Total CO2 (g):", s["total_co2_g"])
print("Vehicles seen:", s["vehicles_seen"])
for vtype, d in s["by_type"].items():
    print(f"  {vtype}: {d['vehicles']} vehicles, total {d['total_co2_g']} g, "
          f"avg {d['avg_co2_g_per_vehicle']} g per vehicle")
print("Top 5 emitters (id, type, grams):")
for row in collector.top_emitters(5):
    print("  ", row)

print("\nSaved results/emissions/day6_timeseries.csv, day6_per_vehicle.csv, day6_summary.json")
if s["total_co2_g"] <= 0:
    print("ERROR: total CO2 is zero - something is wrong")
    sys.exit(1)
print("Day 6 test finished successfully")
