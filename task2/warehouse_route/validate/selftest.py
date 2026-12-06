"""Adversarial PNG mutation and tamper self-test harness for WarehouseRoute."""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from gen.layout import generate_task_family_bundle
from gen.renderer import COMPASS_CX, COMPASS_CY, SCALE_BAR_CX, SCALE_BAR_Y, render_scene
from gen.schema import SKILLS
from validate.witness import PixelWarehouse, extract_warehouse_from_pixels, solve_from_pixels


def _scene_signature(pw: PixelWarehouse) -> dict[str, Any]:
    return {
        "grid_size": pw.grid_size,
        "north_deg": pw.north_deg,
        "meters_per_cell": pw.meters_per_cell,
        "racks": sorted(pw.racks),
        "hazards": sorted(pw.hazards),
        "chevrons": sorted((k, v) for k, v in pw.chevrons.items()),
        "markers": sorted((k, v) for k, v in pw.markers.items()),
    }


def _mutate_erase_hazard(arr: np.ndarray, scene: Any) -> tuple[np.ndarray, str] | None:
    if not scene.hazards:
        return None
    hz = scene.hazards[0]
    mut = arr.copy()
    half = max(16, int(scene.cell_px * 0.34))
    mut[hz.py - half : hz.py + half + 1, hz.px - half : hz.px + half + 1] = 250
    return mut, f"erase_hazard:{hz.hazard_id}"


def _mutate_add_rack_or_hazard(arr: np.ndarray, scene: Any) -> tuple[np.ndarray, str] | None:
    occupied = {(r, c) for r, c in scene.racks} | {(h.row, h.col) for h in scene.hazards}
    occupied |= {(ch.row, ch.col) for ch in scene.chevrons} | {(m.row, m.col) for m in scene.markers}
    for r in range(scene.grid_size):
        for c in range(scene.grid_size):
            if (r, c) not in occupied:
                y0 = scene.grid_y0 + r * scene.cell_px + 6
                x0 = scene.grid_x0 + c * scene.cell_px + 6
                span = scene.cell_px - 12
                mut = arr.copy()
                mut[y0 : y0 + span, x0 : x0 + span] = 35
                return mut, f"add_fake_rack:{r},{c}"
    return None


def _mutate_flip_chevron(arr: np.ndarray, scene: Any) -> tuple[np.ndarray, str] | None:
    if not scene.chevrons:
        return None
    ch = scene.chevrons[0]
    mut = arr.copy()
    half = max(14, int(scene.cell_px * 0.30))
    patch = mut[ch.py - half : ch.py + half + 1, ch.px - half : ch.px + half + 1].copy()
    if ch.direction in ("E", "W"):
        mut[ch.py - half : ch.py + half + 1, ch.px - half : ch.px + half + 1] = patch[:, ::-1]
    else:
        mut[ch.py - half : ch.py + half + 1, ch.px - half : ch.px + half + 1] = patch[::-1, :]
    return mut, f"flip_chevron:{ch.row},{ch.col}"


def _mutate_rotate_compass(arr: np.ndarray, scene: Any) -> tuple[np.ndarray, str] | None:
    mut = arr.copy()
    r = 68
    patch = mut[COMPASS_CY - r : COMPASS_CY + r + 1, COMPASS_CX - r : COMPASS_CX + r + 1].copy()
    # Rotate compass interior 90 degrees
    mut[COMPASS_CY - r : COMPASS_CY + r + 1, COMPASS_CX - r : COMPASS_CX + r + 1] = np.rot90(patch)
    return mut, f"rotate_compass:{scene.north_deg}"


def _mutate_shrink_scale_bar(arr: np.ndarray, scene: Any) -> tuple[np.ndarray, str] | None:
    mut = arr.copy()
    w_bar = scene.scale_bar_cells * scene.cell_px
    bx0 = int(SCALE_BAR_CX - w_bar / 2.0)
    # Paint over half of left dark segment with white to corrupt bar width calibration
    mut[SCALE_BAR_Y - 11 : SCALE_BAR_Y + 12, bx0 : bx0 + w_bar // 4] = 255
    return mut, "corrupt_scale_bar"


def _mutate_swap_markers(arr: np.ndarray, scene: Any) -> tuple[np.ndarray, str] | None:
    if len(scene.markers) < 2:
        return None
    m1, m2 = scene.markers[0], scene.markers[1]
    mut = arr.copy()
    hw = min(24, scene.cell_px // 2 - 4)
    hh = min(12, scene.cell_px // 2 - 6)
    p1 = arr[m1.py - hh : m1.py + hh, m1.px - hw : m1.px + hw].copy()
    p2 = arr[m2.py - hh : m2.py + hh, m2.px - hw : m2.px + hw].copy()
    mut[m1.py - hh : m1.py + hh, m1.px - hw : m1.px + hw] = p2
    mut[m2.py - hh : m2.py + hh, m2.px - hw : m2.px + hw] = p1
    return mut, f"swap_markers:{m1.marker_id}<->{m2.marker_id}"


def run_mutation_selftest(count: int = 30, out_json: str | Path | None = None) -> dict[str, Any]:
    mutators = [
        _mutate_erase_hazard,
        _mutate_add_rack_or_hazard,
        _mutate_flip_chevron,
        _mutate_rotate_compass,
        _mutate_shrink_scale_bar,
        _mutate_swap_markers,
    ]
    total_clean, clean_agreed = 0, 0
    total_mutations, mutations_caught = 0, 0
    by_type: dict[str, dict[str, int]] = {}
    missed: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for i in range(count):
            tier = (i % 3) + 1
            skill = SKILLS[i % len(SKILLS)]
            seed = 600 + i * 7
            b = generate_task_family_bundle(seed, tier, skill, include_twin=False)[0]
            clean_png = tmp / f"st_{i}.png"
            render_scene(b.scene, clean_png)
            total_clean += 1
            clean_ans, clean_pw = solve_from_pixels(clean_png, b.skill, b.params)
            if clean_ans == b.ref_answer:
                clean_agreed += 1
            clean_sig = _scene_signature(clean_pw)

            arr = np.asarray(Image.open(clean_png).convert("RGB"))
            for m_fn in mutators:
                res = m_fn(arr, b.scene)
                if res is None:
                    continue
                mut_arr, mut_lbl = res
                mkind = mut_lbl.split(":")[0]
                by_type.setdefault(mkind, {"total": 0, "caught": 0})
                by_type[mkind]["total"] += 1
                total_mutations += 1
                mp = tmp / f"st_{i}_{mkind}.png"
                Image.fromarray(mut_arr).save(mp, format="PNG")

                caught = False
                try:
                    mut_pw = extract_warehouse_from_pixels(mp)
                    if _scene_signature(mut_pw) != clean_sig:
                        caught = True
                    else:
                        mut_ans, _ = solve_from_pixels(mp, b.skill, b.params)
                        if mut_ans != b.ref_answer:
                            caught = True
                except Exception:
                    caught = True

                if caught:
                    mutations_caught += 1
                    by_type[mkind]["caught"] += 1
                else:
                    missed.append({"task": b.task_id, "mutation": mut_lbl})

    rep = {
        "clean_tasks": total_clean,
        "clean_witness_agreed": clean_agreed,
        "total_mutations": total_mutations,
        "mutations_caught": mutations_caught,
        "detection_rate": round(mutations_caught / max(1, total_mutations), 4),
        "by_mutation_type": by_type,
        "missed_examples": missed[:10],
        "documented_scope": (
            "Detects hazard cone erasure, fake rack insertion, 1-way chevron reversal, "
            "compass rotation tampering, scale-bar width corruption, and marker badge swaps purely from PNG pixels."
        ),
    }
    if out_json is not None:
        p = Path(out_json)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(rep, indent=2), encoding="utf-8")
    return rep


def main() -> None:
    parser = argparse.ArgumentParser(description="Run WarehouseRoute mutation self-test.")
    parser.add_argument("--count", type=int, default=30)
    parser.add_argument("--out", type=str, default="evidence/selftest.json")
    args = parser.parse_args()
    rep = run_mutation_selftest(count=args.count, out_json=args.out)
    print(json.dumps(rep, indent=2))
    if rep["clean_witness_agreed"] != rep["clean_tasks"] or rep["mutations_caught"] != rep["total_mutations"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
