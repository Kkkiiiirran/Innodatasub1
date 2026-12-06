"""Tests for WarehouseRoute zero-JSON pixel witness, nuisance invariance, and 8-check gate."""

from pathlib import Path

from factory.runner import build_dataset
from gen.layout import generate_task_family_bundle
from gen.renderer import render_scene
from gen.schema import SKILLS
from validate.witness import solve_from_pixels


def test_witness_reads_only_png_without_json(tmp_path: Path) -> None:
    for idx, sk in enumerate(SKILLS):
        tier = (idx % 3) + 1
        b = generate_task_family_bundle(seed=500 + idx * 13, tier=tier, skill=sk, include_twin=False)[0]
        png_p = tmp_path / f"{b.task_id}.png"
        render_scene(b.scene, png_p)
        pix_ans, pw = solve_from_pixels(png_p, b.skill, b.params)
        assert pix_ans == b.ref_answer
        assert pw.grid_size == b.scene.grid_size
        assert pw.north_deg == b.scene.north_deg
        assert pw.meters_per_cell == b.scene.meters_per_cell


def test_nuisance_transforms_preserve_witness_answer(tmp_path: Path) -> None:
    for nuis in ("nuisance_theme", "nuisance_border", "nuisance_jpeg", "nuisance_rot90"):
        bundles = generate_task_family_bundle(seed=711, tier=2, skill="rotated_compass_exit", include_twin=False, nuisance_kind=nuis)
        b_nuis = [b for b in bundles if b.variant == nuis][0]
        png_p = tmp_path / f"{b_nuis.task_id}.png"
        render_scene(b_nuis.scene, png_p, nuisance_kind=nuis)
        pix_ans, _ = solve_from_pixels(png_p, b_nuis.skill, b_nuis.params)
        assert pix_ans == b_nuis.ref_answer


def test_factory_passes_all_8_checks(tmp_path: Path) -> None:
    man = build_dataset(tmp_path, seed=3100, base_count=5, tiers=(1, 2, 3), include_twins=True, include_nuisance=True, repro_sample=2)
    assert man["accepted_base_groups"] == 5
    assert man["accepted_tasks"] >= 10
    assert (tmp_path / "tasks.jsonl").exists()
    assert (tmp_path / "manifest.json").exists()
