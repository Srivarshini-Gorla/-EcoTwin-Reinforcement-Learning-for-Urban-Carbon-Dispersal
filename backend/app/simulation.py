from __future__ import annotations

# Deterministic traffic model: moves vehicles and calculates carbon hotspot data.

import math
import random
from dataclasses import dataclass
from typing import Final

# Simulation snapshots remain JSON-serializable for both REST and WebSocket consumers.

GRID_SIZE: Final = 3
VEHICLE_COUNT: Final = 24
VEHICLE_TYPES: Final = ("car", "bus", "truck", "taxi")
WORLD_LIMIT: Final = 0.52
MAX_STEP: Final = 1000
PHASE_NAMES: Final = ("north-south", "north-south-yellow", "east-west", "east-west-yellow")


@dataclass
class Vehicle:
    vehicle_id: str
    x: float
    y: float
    direction: str
    vehicle_type: str
    speed: float
    stopped: bool = False
    wait_time: float = 0.0


@dataclass
class Intersection:
    row: int
    col: int
    phase: int = 0

    def as_dict(self) -> dict:
        return {
            "id": f"i-{self.row}-{self.col}",
            "row": self.row,
            "col": self.col,
            "phase": self.phase,
            "state": PHASE_NAMES[self.phase],
        }


class CitySimulation:
    """Small deterministic traffic and carbon model with a SUMO-like state API."""

    def __init__(
        self,
        seed: int = 42,
        grid_size: int = GRID_SIZE,
        vehicle_count: int = VEHICLE_COUNT,
        max_step: int = MAX_STEP,
    ):
        if grid_size < 1:
            raise ValueError("grid_size must be at least 1")
        if vehicle_count < 1:
            raise ValueError("vehicle_count must be at least 1")
        if max_step < 1:
            raise ValueError("max_step must be at least 1")
        self.seed = seed
        self.grid_size = grid_size
        self.vehicle_count = vehicle_count
        self.max_step = max_step
        self.random = random.Random(seed)
        self.step_count = 0
        self.total_wait = 0.0
        self.total_emissions = 0.0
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
                vehicle_type=VEHICLE_TYPES[index % len(VEHICLE_TYPES)],
                speed=self.random.uniform(0.018, 0.045),
            )
            for index in range(vehicle_count)
        ]

    def reset(self) -> dict:
        self.random.seed(self.seed)
        self.step_count = 0
        self.total_wait = 0.0
        self.total_emissions = 0.0
        for intersection in self.intersections:
            intersection.phase = 0
        for index, vehicle in enumerate(self.vehicles):
            vehicle.x = self.random.uniform(-0.45, 0.45)
            vehicle.y = self.random.uniform(-0.45, 0.45)
            vehicle.direction = ("N", "S", "E", "W")[index % 4]
            vehicle.vehicle_type = VEHICLE_TYPES[index % len(VEHICLE_TYPES)]
            vehicle.speed = self.random.uniform(0.018, 0.045)
            vehicle.stopped = False
            vehicle.wait_time = 0.0
        return self.snapshot()

    def set_phase(self, intersection_id: str, phase: int) -> bool:
        if not isinstance(phase, int):
            raise TypeError("phase must be an integer")
        if phase < 0 or phase > 3:
            raise ValueError("phase must be between 0 and 3")
        for intersection in self.intersections:
            if intersection.as_dict()["id"] == intersection_id:
                intersection.phase = phase
                return True
        return False

    def set_all_phases(self, phase: int) -> None:
        if not isinstance(phase, int):
            raise TypeError("phase must be an integer")
        if phase < 0 or phase > 3:
            raise ValueError("phase must be between 0 and 3")
        for intersection in self.intersections:
            intersection.phase = phase

    def step(self, action: int = 0) -> dict:
        if not isinstance(action, int):
            raise TypeError("action must be an integer")
        if action < 0:
            raise ValueError("action must be non-negative")
        action_space = len(self.intersections) * 4
        if action >= action_space:
            raise ValueError(f"action must be between 0 and {action_space - 1}")
        self.step_count += 1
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
                vehicle.x - self.intersection_position(intersection.col),
                vehicle.y - self.intersection_position(intersection.row),
            ) < 0.075
            vehicle.stopped = red_phase and near_light

            effective_speed = 0.0 if vehicle.stopped else vehicle.speed
            if vehicle.stopped:
                vehicle.wait_time += 1.0
            else:
                vehicle.wait_time = max(0.0, vehicle.wait_time - 0.15)
            if vehicle.direction == "N":
                vehicle.y -= effective_speed
            elif vehicle.direction == "S":
                vehicle.y += effective_speed
            elif vehicle.direction == "E":
                vehicle.x += effective_speed
            else:
                vehicle.x -= effective_speed

            if vehicle.x > WORLD_LIMIT:
                vehicle.x = -WORLD_LIMIT
            if vehicle.x < -WORLD_LIMIT:
                vehicle.x = WORLD_LIMIT
            if vehicle.y > WORLD_LIMIT:
                vehicle.y = -WORLD_LIMIT
            if vehicle.y < -WORLD_LIMIT:
                vehicle.y = WORLD_LIMIT

            total_wait += 1.0 if vehicle.stopped else 0.0
            total_emissions += (2.0 if vehicle.stopped else effective_speed * 12.0)

        self.total_wait += total_wait
        self.total_emissions += total_emissions
        return self.snapshot(total_wait, total_emissions)

    def nearest_intersection(self, vehicle: Vehicle) -> Intersection:
        def distance(intersection: Intersection) -> float:
            cx = self.intersection_position(intersection.col)
            cy = self.intersection_position(intersection.row)
            return math.hypot(vehicle.x - cx, vehicle.y - cy)

        return min(self.intersections, key=distance)

    def intersection_position(self, index: int) -> float:
        return -0.5 + (index + 0.5) / self.grid_size

    def snapshot(self, total_wait: float = 0.0, total_emissions: float = 0.0) -> dict:
        """Return a JSON-ready state snapshot with current metrics and carbon hotspots."""
        active_vehicles = sum(not vehicle.stopped for vehicle in self.vehicles)
        stopped_vehicles = len(self.vehicles) - active_vehicles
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
            "done": self.step_count >= self.max_step,
            "running": True,
            "vehicles": [
                {
                    "id": vehicle.vehicle_id,
                    "x": round(vehicle.x, 4),
                    "y": round(vehicle.y, 4),
                    "direction": vehicle.direction,
                    "type": vehicle.vehicle_type,
                    "speed": round(vehicle.speed, 4),
                    "stopped": vehicle.stopped,
                }
                for vehicle in self.vehicles
            ],
            "intersections": [intersection.as_dict() for intersection in self.intersections],
            "carbon_cells": hotspots,
            "metrics": {
                "total_co2": round(self.total_emissions * 0.08 + self.step_count * 0.35, 3),
                "average_wait": round(sum(vehicle.wait_time for vehicle in self.vehicles) / len(self.vehicles), 3),
                "last_step_wait": round(total_wait / len(self.vehicles), 3),
                "active_vehicles": active_vehicles,
                "stopped_vehicles": stopped_vehicles,
                "throughput": active_vehicles / len(self.vehicles),
            },
        }

    def carbon_cells(self) -> list[dict]:
        cells = []
        for row in range(self.grid_size):
            for col in range(self.grid_size):
                cx = self.intersection_position(col)
                cy = self.intersection_position(row)
                concentration = sum(
                    math.exp(-((vehicle.x - cx) ** 2 + (vehicle.y - cy) ** 2) * 18)
                    for vehicle in self.vehicles
                )
                intensity = min(1.0, concentration / 5.5)
                cells.append({"x": cx, "y": cy, "intensity": intensity})
        return cells
