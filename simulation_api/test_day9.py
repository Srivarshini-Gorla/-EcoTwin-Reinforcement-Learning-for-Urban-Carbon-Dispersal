import json
import os
import sys

from sumo_controller import SumoController
from geo_utils import GeoMapper

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MAP_DIR = os.path.join(BASE_DIR, "..", "results", "map")
EMI_DIR = os.path.join(BASE_DIR, "..", "results", "emissions")
os.makedirs(MAP_DIR, exist_ok=True)

mapper = GeoMapper()
errors = []

# 1. map data file
data = mapper.build_map_data()
with open(os.path.join(MAP_DIR, "day9_map_data.json"), "w") as f:
    json.dump(data, f, indent=2)
print("Network size (m):", data["network_size_m"])
print("Centre:", data["center"])
print("Bounds:", data["bounds"])
print("Road edges:", len(data["roads"]["features"]))
print("Traffic-light intersections:", len(data["intersections"]))
for it in data["intersections"]:
    print("  ", it)
if not data["roads"]["features"]:
    errors.append("no road edges found")
if not data["intersections"]:
    errors.append("no traffic-light intersections found")

# 2. round trip x,y -> lat/lon -> x,y must be exact
worst = 0.0
for (x, y) in [(mapper.xmin, mapper.ymin), (mapper.xmax, mapper.ymax), (mapper.cx, mapper.cy), (123.4, 56.7)]:
    lat, lon = mapper.xy_to_latlon(x, y)
    x2, y2 = mapper.latlon_to_xy(lat, lon)
    worst = max(worst, abs(x - x2), abs(y - y2))
print(f"\nRound-trip worst error: {worst:.6f} m")
if worst > 0.01:
    errors.append("round trip error too large")

# 3. live vehicles must land inside the map bounds
sim = SumoController(gui=False)
sim.start()
for _ in range(120):
    sim.step()
vehicles = sim.get_vehicle_data()
sim.close()
geo = mapper.vehicles_to_geo(vehicles)
b = data["bounds"]
outside = [v for v in geo if not (b["south"] <= v["lat"] <= b["north"] and b["west"] <= v["lon"] <= b["east"])]
print(f"\nVehicles at step 120: {len(geo)}, outside map bounds: {len(outside)}")
for v in geo[:3]:
    print("  ", {k: v[k] for k in ("id", "x", "y", "lat", "lon", "speed")})
if not geo:
    errors.append("no vehicles at step 120")
if outside:
    errors.append("some vehicles are outside the map bounds")

# 4. heatmap conversion (needs Day 8 output)
grid_path = os.path.join(EMI_DIR, "day8_grid_final.json")
if os.path.exists(grid_path):
    n = mapper.convert_heatmap(grid_path, os.path.join(EMI_DIR, "day9_heatmap_geo.json"))
    print(f"\nHeatmap cells converted to lat/lon: {n}")
    if n == 0:
        errors.append("heatmap has zero cells")
else:
    errors.append("results/emissions/day8_grid_final.json not found - run test_day8.py first")

print("\nSaved results/map/day9_map_data.json and results/emissions/day9_heatmap_geo.json")
if errors:
    print("\nERRORS:")
    for e in errors:
        print(" -", e)
    sys.exit(1)
print("Day 9 test finished successfully")
