import os
import sys

from sumo_controller import SumoController
from emission_grid import EmissionGrid

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "..", "results", "emissions")

sim = SumoController(gui=False)
sim.start()
grid = EmissionGrid(cell_size=50.0, decay=0.98, tl_radius=60.0)
grid.start()
print(f"Grid: {grid.cols} x {grid.rows} cells of {grid.cell_size} m, origin=({grid.xmin}, {grid.ymin})")

for i in range(590):
    sim.step()
    grid.update()
    if i % 100 == 0:
        hot = max(grid.get_heatmap(), key=lambda c: c["intensity_g"], default=None)
        print(f"Step {i}: hottest cell now = {hot['col'], hot['row']} intensity {hot['intensity_g']} g" if hot else f"Step {i}: no emissions yet")

sim.close()
grid.save(OUT_DIR, tag="day8")

total, cells_g, edges_g = grid.totals_check()
print("\n===== Day 8 emission aggregation =====")
print("Total CO2 (g)           :", total)
print("Sum over grid cells (g) :", cells_g)
print("Sum over edges (g)      :", edges_g)
print("\nTop 5 edges (edge, grams):")
for row in grid.top_edges(5):
    print("  ", row)
print("\nTop 5 cells (cumulative):")
for c in grid.top_cells(5):
    print(f"   cell ({c['col']},{c['row']}) centre=({c['x']}, {c['y']}) cumulative={c['cumulative_g']} g")
print("\nPollution within 60 m of each intersection:")
for tl, d in grid.get_intersection_pollution().items():
    print("  ", tl, d)
print("\nSaved results/emissions/day8_grid_final.json, day8_grid_frames.json, day8_edges.csv, day8_intersections.csv")

ok = total > 0 and abs(total - cells_g) < 0.01 and abs(total - edges_g) < 0.01
if not ok:
    print("ERROR: totals do not match or are zero")
    sys.exit(1)
print("Totals match. Day 8 test finished successfully")
