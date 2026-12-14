from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Iterable


GRID_SIZE = 3
VEHICLE_COUNT = 24


@dataclass
class Vehicle:
    vehicle_id: str
    x: float
    y: float
    direction: str
    speed: float
    stopped: bool = False


@dataclass
class Intersection:
    row: int
    col: int
    phase: int = 0

    def as_dict(self) -> dict:
        names = ("north-south", "north-south-yellow", "east-west", "east-west-yellow")
        return {
            "id": f"i-{self.row}-{self.col}",
            "row": self.row,
            "col": self.col,
            "phase": self.phase,
            "state": names[self.phase],
        }


class CitySimulation:
    """Small deterministic traffic and carbon model with a SUMO-like state API."""

    def __init__(self, seed: int = 42, grid_size: int = GRID_SIZE):
        self.grid_size = grid_size
        self.random = random.Random(seed)
        self.step_count = 0
        self.intersections = [
            Intersection(row=row, col=col)
            for row in range(grid_size)
            for col in range(grid_size)
        ]
        self.vehicles = [
            Vehicle(
                vehicle_id=f"veh-{index}",
                x=self.random.uniform(-0.45, 0.45),
                y=self.random.uniform(-0.45, 0.45),
                direction=("N", "S", "E", "W")[index % 4],
                speed=self.random.uniform(0.018, 0.045),
            )
            for index in range(VEHICLE_COUNT)
        ]

    def reset(self) -> dict:
        self.step_count = 0
        for intersection in self.intersections:
            intersection.phase = 0
        for index, vehicle in enumerate(self.vehicles):
            vehicle.x = self.random.uniform(-0.45, 0.45)
            vehicle.y = self.random.uniform(-0.45, 0.45)
            vehicle.direction = ("N", "S", "E", "W")[index % 4]
            vehicle.speed = self.random.uniform(0.018, 0.045)
            vehicle.stopped = False
        return self.snapshot()

    def set_phase(self, intersection_id: str, phase: int) -> bool:
        for intersection in self.intersections:
            if intersection.as_dict()["id"] == intersection_id:
                intersection.phase = max(0, min(3, phase))
                return True
        return False

    def set_all_phases(self, phase: int) -> None:
        phase = max(0, min(3, phase))
        for intersection in self.intersections:
            intersection.phase = phase

    def step(self, action: int = 0) -> dict:
        self.step_count += 1

        if action < 0:
            action = 0
        if action >= len(self.intersections) * 4:
            action = len(self.intersections) * 4 - 1

        if action:
            intersection_index = action // 4
            intersection = self.intersections[intersection_index]
            intersection.phase = action % 4

        total_wait = 0.0
        total_emissions = 0.0
        for vehicle in self.vehicles:
            intersection = self.nearest_intersection(vehicle)
            red_phase = (
                intersection.phase in (2, 3)
                if vehicle.direction in ("N", "S")
                else intersection.phase in (0, 1)
            )
            near_light = math.hypot(
                vehicle.x - (intersection.col / self.grid_size - 0.5),
                vehicle.y - (intersection.row / self.grid_size - 0.5),
            ) < 0.075
            vehicle.stopped = red_phase and near_light

            effective_speed = 0.0 if vehicle.stopped else vehicle.speed
            if vehicle.direction == "N":
                vehicle.y -= effective_speed
            elif vehicle.direction == "S":
                vehicle.y += effective_speed
            elif vehicle.direction == "E":
                vehicle.x += effective_speed
            else:
                vehicle.x -= effective_speed

            if vehicle.x > 0.52:
                vehicle.x = -0.52
            if vehicle.x < -0.52:
                vehicle.x = 0.52
            if vehicle.y > 0.52:
                vehicle.y = -0.52
            if vehicle.y < -0.52:
                vehicle.y = 0.52

            total_wait += 1.0 if vehicle.stopped else 0.0
            total_emissions += (2.0 if vehicle.stopped else effective_speed * 12.0)

        return self.snapshot(total_wait, total_emissions)

    def nearest_intersection(self, vehicle: Vehicle) -> Intersection:
        def distance(intersection: Intersection) -> float:
            cx = intersection.col / self.grid_size - 0.5 + 1 / (2 * self.grid_size)
            cy = intersection.row / self.grid_size - 0.5 + 1 / (2 * self.grid_size)
            return math.hypot(vehicle.x - cx, vehicle.y - cy)

        return min(self.intersections, key=distance)

    def snapshot(self, total_wait: float = 0.0, total_emissions: float = 0.0) -> dict:
        carbon = self.carbon_cells()
        hotspots = [
            {
                "x": round(value["x"], 4),
                "y": round(value["y"], 4),
                "intensity": round(value["intensity"], 4),
            }
            for value in carbon
        ]
        return {
            "step": self.step_count,
            "running": True,
            "vehicles": [
                {
                    "id": vehicle.vehicle_id,
                    "x": round(vehicle.x, 4),
                    "y": round(vehicle.y, 4),
                    "direction": vehicle.direction,
                    "speed": round(vehicle.speed, 4),
                    "stopped": vehicle.stopped,
                }
                for vehicle in self.vehicles
            ],
            "intersections": [intersection.as_dict() for intersection in self.intersections],
            "carbon_cells": hotspots,
            "metrics": {
                "total_co2": round(total_emissions * 0.08 + self.step_count * 0.35, 3),
                "average_wait": round(total_wait / len(self.vehicles), 3),
                "active_vehicles": len([vehicle for vehicle in self.vehicles if not vehicle.stopped]),
                "stopped_vehicles": len([vehicle for vehicle in self.vehicles if vehicle.stopped]),
            },
        }

    def carbon_cells(self) -> list[dict]:
        cells = []
        for row in range(self.grid_size):
            for col in range(self.grid_size):
                cx = col / self.grid_size - 0.5 + 1 / (2 * self.grid_size)
                cy = row / self.grid_size - 0.5 + 1 / (2 * self.grid_size)
                concentration = sum(
                    math.exp(-((vehicle.x - cx) ** 2 + (vehicle.y - cy) ** 2) * 18)
                    for vehicle in self.vehicles
                )
                intensity = min(1.0, concentration / 5.5)
                cells.append({"x": cx, "y": cy, "intensity": intensity})
        return cells
