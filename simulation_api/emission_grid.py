import csv
import json
import math
import os

import traci


class EmissionGrid:
    """Spreads vehicle CO2 (SUMO reports mg/s) onto grid cells, edges and intersections.

    The result is an emission-intensity estimate. It is NOT atmospheric dispersion.
    intensity = decayed running sum of emissions, so it builds up where vehicles
    wait and fades where traffic clears.
    """

    def __init__(self, cell_size=50.0, decay=0.98, tl_radius=60.0, frame_every=30):
        self.cell_size = cell_size
        self.decay = decay
        self.tl_radius = tl_radius
        self.frame_every = frame_every
        self.cell_total_mg = {}       # (col, row) -> cumulative mg
        self.cell_intensity_mg = {}   # (col, row) -> decayed mg
        self.edge_total_mg = {}       # edge label -> cumulative mg
        self.tl_total_mg = {}         # tl id -> cumulative mg within radius
        self.tl_now_mg_s = {}         # tl id -> mg/s in the last step
        self.total_mg = 0.0
        self.frames = []
        self.steps = 0

    def start(self):
        (xmin, ymin), (xmax, ymax) = traci.simulation.getNetBoundary()
        self.xmin, self.ymin = xmin, ymin
        self.cols = max(1, math.ceil((xmax - xmin) / self.cell_size))
        self.rows = max(1, math.ceil((ymax - ymin) / self.cell_size))
        self.dt = traci.simulation.getDeltaT()
        self.tl_pos = {}
        for tl in traci.trafficlight.getIDList():
            try:
                self.tl_pos[tl] = traci.junction.getPosition(tl)
            except traci.TraCIException:
                pass
            self.tl_total_mg[tl] = 0.0
            self.tl_now_mg_s[tl] = 0.0

    @staticmethod
    def _edge_label(road_id):
        if road_id.startswith(":"):
            return "junction:" + road_id[1:].rsplit("_", 1)[0]
        return road_id

    def _cell(self, x, y):
        col = int((x - self.xmin) // self.cell_size)
        row = int((y - self.ymin) // self.cell_size)
        return (min(self.cols - 1, max(0, col)), min(self.rows - 1, max(0, row)))

    def update(self):
        """Call once after every simulation step. Returns total mg/s this step."""
        self.steps += 1
        for k in self.cell_intensity_mg:
            self.cell_intensity_mg[k] *= self.decay
        for tl in self.tl_now_mg_s:
            self.tl_now_mg_s[tl] = 0.0

        step_rate = 0.0
        for vid in traci.vehicle.getIDList():
            rate = traci.vehicle.getCO2Emission(vid)   # mg/s
            emitted = rate * self.dt
            x, y = traci.vehicle.getPosition(vid)
            cell = self._cell(x, y)
            edge = self._edge_label(traci.vehicle.getRoadID(vid))

            self.cell_total_mg[cell] = self.cell_total_mg.get(cell, 0.0) + emitted
            self.cell_intensity_mg[cell] = self.cell_intensity_mg.get(cell, 0.0) + emitted
            self.edge_total_mg[edge] = self.edge_total_mg.get(edge, 0.0) + emitted
            for tl, (tx, ty) in self.tl_pos.items():
                if math.hypot(x - tx, y - ty) <= self.tl_radius:
                    self.tl_total_mg[tl] += emitted
                    self.tl_now_mg_s[tl] += rate
            self.total_mg += emitted
            step_rate += rate

        if self.steps % self.frame_every == 0:
            self.frames.append({
                "time": traci.simulation.getTime(),
                "cells": [[c, r, round(v / 1000.0, 3)]
                          for (c, r), v in self.cell_intensity_mg.items() if v > 1.0],
            })
        return step_rate

    def get_heatmap(self):
        """List of cells with centre x/y (SUMO metres), cumulative grams, intensity grams
        and level (0..1, relative to the current maximum)."""
        peak = max(self.cell_intensity_mg.values(), default=0.0)
        cells = []
        for (c, r), total in self.cell_total_mg.items():
            inten = self.cell_intensity_mg.get((c, r), 0.0)
            cells.append({
                "col": c, "row": r,
                "x": round(self.xmin + (c + 0.5) * self.cell_size, 1),
                "y": round(self.ymin + (r + 0.5) * self.cell_size, 1),
                "cumulative_g": round(total / 1000.0, 3),
                "intensity_g": round(inten / 1000.0, 3),
                "level": round(inten / peak, 3) if peak > 0 else 0.0,
            })
        return cells

    def get_intersection_pollution(self):
        return {tl: {"co2_now_mg_per_s": round(self.tl_now_mg_s[tl], 2),
                     "cumulative_g": round(self.tl_total_mg[tl] / 1000.0, 3)}
                for tl in self.tl_total_mg}

    def top_edges(self, n=5):
        ranked = sorted(self.edge_total_mg.items(), key=lambda kv: kv[1], reverse=True)
        return [(e, round(mg / 1000.0, 2)) for e, mg in ranked[:n]]

    def top_cells(self, n=5):
        cells = sorted(self.get_heatmap(), key=lambda c: c["cumulative_g"], reverse=True)
        return cells[:n]

    def totals_check(self):
        cells_g = sum(self.cell_total_mg.values()) / 1000.0
        edges_g = sum(self.edge_total_mg.values()) / 1000.0
        return round(self.total_mg / 1000.0, 3), round(cells_g, 3), round(edges_g, 3)

    def save(self, out_dir, tag="day8"):
        os.makedirs(out_dir, exist_ok=True)
        grid = {
            "note": "Emission-intensity estimate from SUMO vehicle emissions, not atmospheric dispersion.",
            "cell_size_m": self.cell_size, "decay_per_step": self.decay,
            "cols": self.cols, "rows": self.rows,
            "origin_x": self.xmin, "origin_y": self.ymin,
            "coordinates": "SUMO metres (lat/lon conversion planned for Day 9)",
            "cells": self.get_heatmap(),
        }
        with open(os.path.join(out_dir, f"{tag}_grid_final.json"), "w") as f:
            json.dump(grid, f, indent=2)
        with open(os.path.join(out_dir, f"{tag}_grid_frames.json"), "w") as f:
            json.dump({"cell_size_m": self.cell_size, "origin_x": self.xmin,
                       "origin_y": self.ymin, "frames": self.frames}, f)
        with open(os.path.join(out_dir, f"{tag}_edges.csv"), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["edge", "total_co2_g"])
            for e, mg in sorted(self.edge_total_mg.items(), key=lambda kv: -kv[1]):
                w.writerow([e, round(mg / 1000.0, 3)])
        with open(os.path.join(out_dir, f"{tag}_intersections.csv"), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["intersection", "cumulative_g_within_radius", "radius_m"])
            for tl, mg in self.tl_total_mg.items():
                w.writerow([tl, round(mg / 1000.0, 3), self.tl_radius])
