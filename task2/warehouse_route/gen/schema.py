"""Canonical data schemas, constants, and difficulty profiles for WarehouseRoute."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any

CANVAS_W = 1600
CANVAS_H = 1200

SKILLS = [
    "shortest_legal_steps",
    "rotated_compass_exit",
    "scale_distance_m",
    "multi_stop_feasibility",
    "barrier_impact",
]

ANSWER_TYPES = {
    "shortest_legal_steps": "integer",
    "rotated_compass_exit": "mcq",
    "scale_distance_m": "integer",
    "multi_stop_feasibility": "yes_no",
    "barrier_impact": "mcq",
}

COMPASS_8 = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]

REFERENCES = [
    "ISO 3691-4 (Driverless Industrial Trucks & AMR Safety Zones)",
    "ANSI/MH16.1 (Industrial Steel Storage Rack & Aisle Layout)",
    "OSHA 1910.176 / 1910.37 (Clear Aisle & Emergency Egress Routing)",
]

DIFFICULTY_PROFILES: dict[int, dict[str, Any]] = {
    1: {
        "grid_size": 8,
        "cell_px": 104,
        "min_hazards": 1,
        "max_hazards": 2,
        "one_way_target": 4,
        "north_choices": [0, 90],
        "scale_ticks": "labelled",
        "theme": "warehouse_light",
    },
    2: {
        "grid_size": 10,
        "cell_px": 86,
        "min_hazards": 2,
        "max_hazards": 3,
        "one_way_target": 7,
        "north_choices": [90, 180, 270],
        "scale_ticks": "end_only",
        "theme": "warehouse_light",
    },
    3: {
        "grid_size": 12,
        "cell_px": 72,
        "min_hazards": 3,
        "max_hazards": 5,
        "one_way_target": 10,
        "north_choices": [90, 180, 270],
        "scale_ticks": "half_unlabelled",
        "theme": "monochrome_cad",
    },
}


@dataclass
class MarkerSpec:
    marker_id: str  # "ST", "B1", "B2", "B3", "DK", "E1", "E2", "E3", "C1"
    kind: str  # "start" | "bin" | "dock" | "exit" | "checkpoint"
    row: int
    col: int
    px: int
    py: int


@dataclass
class ChevronSpec:
    row: int
    col: int
    direction: str  # "N" | "S" | "E" | "W"
    px: int
    py: int


@dataclass
class HazardSpec:
    hazard_id: str
    row: int
    col: int
    px: int
    py: int


@dataclass
class WarehouseSceneSpec:
    scene_id: str
    seed: int
    tier: int
    sheet_code: str
    grid_size: int
    grid_x0: int
    grid_y0: int
    cell_px: int
    north_deg: int  # 0=Up, 90=Right, 180=Down, 270=Left
    meters_per_cell: int
    scale_bar_cells: int
    scale_ticks: str  # "labelled" | "end_only" | "half_unlabelled"
    theme: str  # "warehouse_light" | "blueprint_amber" | "monochrome_cad"
    racks: list[list[int]]  # [[row, col], ...]
    hazards: list[HazardSpec]
    chevrons: list[ChevronSpec]
    markers: list[MarkerSpec]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "WarehouseSceneSpec":
        return cls(
            scene_id=data["scene_id"],
            seed=int(data["seed"]),
            tier=int(data["tier"]),
            sheet_code=data["sheet_code"],
            grid_size=int(data["grid_size"]),
            grid_x0=int(data["grid_x0"]),
            grid_y0=int(data["grid_y0"]),
            cell_px=int(data["cell_px"]),
            north_deg=int(data["north_deg"]),
            meters_per_cell=int(data["meters_per_cell"]),
            scale_bar_cells=int(data["scale_bar_cells"]),
            scale_ticks=data["scale_ticks"],
            theme=data["theme"],
            racks=[[int(r), int(c)] for r, c in data["racks"]],
            hazards=[HazardSpec(**h) for h in data["hazards"]],
            chevrons=[ChevronSpec(**ch) for ch in data["chevrons"]],
            markers=[MarkerSpec(**m) for m in data["markers"]],
        )


def canonical_json_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()
