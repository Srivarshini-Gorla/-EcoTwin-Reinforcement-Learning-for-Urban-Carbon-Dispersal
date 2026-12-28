import json
import math
import os
import sys

if "SUMO_HOME" in os.environ:
    sys.path.append(os.path.join(os.environ["SUMO_HOME"], "tools"))
import sumolib

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
NET_FILE = os.path.join(BASE_DIR, "sumo_network", "network.net.xml")

# Mock location for the grid (the generated network has no real-world position).
# Change these two numbers to move the whole city on the map.
DEFAULT_ANCHOR_LAT = 13.0827
DEFAULT_ANCHOR_LON = 80.2707

M_PER_DEG_LAT = 111320.0


class GeoMapper:
    """Converts SUMO network metres (x east, y north) to lat/lon and back.

    The centre of the network is placed at the anchor. Uses a local flat-earth
    approximation, which is accurate for a city-sized area.
    """

    def __init__(self, net_file=NET_FILE, anchor_lat=DEFAULT_ANCHOR_LAT, anchor_lon=DEFAULT_ANCHOR_LON):
        self.net = sumolib.net.readNet(net_file)
        xmin, ymin, xmax, ymax = self.net.getBoundary()
        self.xmin, self.ymin, self.xmax, self.ymax = xmin, ymin, xmax, ymax
        self.cx = (xmin + xmax) / 2.0
        self.cy = (ymin + ymax) / 2.0
        self.anchor_lat = anchor_lat
        self.anchor_lon = anchor_lon
        self.m_per_deg_lon = M_PER_DEG_LAT * math.cos(math.radians(anchor_lat))

    def xy_to_latlon(self, x, y):
        lat = self.anchor_lat + (y - self.cy) / M_PER_DEG_LAT
        lon = self.anchor_lon + (x - self.cx) / self.m_per_deg_lon
        return lat, lon

    def latlon_to_xy(self, lat, lon):
        x = self.cx + (lon - self.anchor_lon) * self.m_per_deg_lon
        y = self.cy + (lat - self.anchor_lat) * M_PER_DEG_LAT
        return x, y

    def bounds(self, pad_m=30.0):
        south, west = self.xy_to_latlon(self.xmin - pad_m, self.ymin - pad_m)
        north, east = self.xy_to_latlon(self.xmax + pad_m, self.ymax + pad_m)
        return {"south": south, "west": west, "north": north, "east": east}

    def vehicles_to_geo(self, vehicles):
        """Adds lat and lon to each vehicle dict from SumoController.get_vehicle_data()."""
        out = []
        for v in vehicles:
            lat, lon = self.xy_to_latlon(v["x"], v["y"])
            d = dict(v)
            d["lat"] = round(lat, 7)
            d["lon"] = round(lon, 7)
            out.append(d)
        return out

    def build_map_data(self):
        features = []
        for edge in self.net.getEdges(withInternal=False):
            coords = []
            for (x, y) in edge.getShape(includeJunctions=True):
                lat, lon = self.xy_to_latlon(x, y)
                coords.append([round(lon, 7), round(lat, 7)])   # GeoJSON order: [lon, lat]
            features.append({
                "type": "Feature",
                "properties": {"edge_id": edge.getID(), "lanes": edge.getLaneNumber(),
                               "speed_limit_mps": round(edge.getSpeed(), 2)},
                "geometry": {"type": "LineString", "coordinates": coords},
            })

        intersections = []
        for node in self.net.getNodes():
            if node.getType() == "traffic_light":
                x, y = node.getCoord()
                lat, lon = self.xy_to_latlon(x, y)
                intersections.append({"id": node.getID(), "x": round(x, 2), "y": round(y, 2),
                                      "lat": round(lat, 7), "lon": round(lon, 7)})

        lat_c, lon_c = self.xy_to_latlon(self.cx, self.cy)
        return {
            "note": "Mock location. Network coordinates were mapped to lat/lon around an anchor point.",
            "geojson_coordinate_order": "[lon, lat]. Leaflet markers use [lat, lon].",
            "anchor": {"lat": self.anchor_lat, "lon": self.anchor_lon},
            "center": {"lat": round(lat_c, 7), "lon": round(lon_c, 7)},
            "bounds": {k: round(v, 7) for k, v in self.bounds().items()},
            "network_size_m": {"width": round(self.xmax - self.xmin, 1), "height": round(self.ymax - self.ymin, 1)},
            "roads": {"type": "FeatureCollection", "features": features},
            "intersections": intersections,
        }

    def convert_heatmap(self, grid_json_path, out_path):
        """Converts the Day 8 heatmap file (SUMO metres) to lat/lon cells with corner polygons."""
        with open(grid_json_path) as f:
            grid = json.load(f)
        half = grid["cell_size_m"] / 2.0
        cells = []
        for c in grid["cells"]:
            lat, lon = self.xy_to_latlon(c["x"], c["y"])
            corners = []
            for dx, dy in ((-half, -half), (half, -half), (half, half), (-half, half), (-half, -half)):
                la, lo = self.xy_to_latlon(c["x"] + dx, c["y"] + dy)
                corners.append([round(lo, 7), round(la, 7)])
            cells.append({
                "col": c["col"], "row": c["row"],
                "lat": round(lat, 7), "lon": round(lon, 7),
                "cumulative_g": c["cumulative_g"],
                "intensity_g": c["intensity_g"],
                "level": c["level"],
                "polygon": corners,
            })
        out = {
            "note": grid.get("note", ""),
            "cell_size_m": grid["cell_size_m"],
            "geojson_coordinate_order": "[lon, lat]",
            "cells": cells,
        }
        with open(out_path, "w") as f:
            json.dump(out, f, indent=2)
        return len(cells)
