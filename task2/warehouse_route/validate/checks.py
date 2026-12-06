"""8-Check automated trust gauntlet for WarehouseRoute tasks."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from gen.layout import TaskBundle, generate_task_family_bundle
from gen.renderer import THEMES, RenderMetadata, render_scene
from gen.schema import (
    ANSWER_TYPES,
    CANVAS_H,
    CANVAS_W,
    SKILLS,
    WarehouseSceneSpec,
    canonical_json_bytes,
    sha256_bytes,
    sha256_file,
)
from gen.solver import solve_independent
from validate.witness import solve_from_pixels


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class TaskValidationReport:
    task_id: str
    passed: bool
    checks: list[CheckResult] = field(default_factory=list)

    @property
    def failed_checks(self) -> list[str]:
        return [c.name for c in self.checks if not c.passed]


def compute_dhash64(png_path: str | Path) -> int:
    img = Image.open(png_path).convert("L").resize((9, 8), Image.Resampling.BILINEAR)
    arr = np.asarray(img, dtype=np.int16)
    diff = arr[:, 1:] > arr[:, :-1]
    bits = 0
    for val in diff.flatten():
        bits = (bits << 1) | int(bool(val))
    return bits


def hamming_distance64(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def check_schema(record: dict[str, Any]) -> CheckResult:
    required = {
        "task_id",
        "seed",
        "tier",
        "skill",
        "question",
        "answer_type",
        "ref_answer",
        "params",
        "steps",
        "decoy_answers",
        "variant",
        "twin_group",
        "references",
        "data_sha256",
        "image_sha256",
        "clean_image",
        "data_path",
    }
    missing = sorted(required - set(record.keys()))
    if missing:
        return CheckResult("schema", False, f"Missing keys: {missing}")
    if record["skill"] not in SKILLS:
        return CheckResult("schema", False, f"Invalid skill {record['skill']}")
    expected_at = ANSWER_TYPES[record["skill"]]
    if record["answer_type"] != expected_at:
        return CheckResult("schema", False, f"answer_type={record['answer_type']} != {expected_at}")
    if not record["references"]:
        return CheckResult("schema", False, "Empty references")
    if record["answer_type"] == "integer":
        try:
            int(str(record["ref_answer"]).strip())
        except ValueError:
            return CheckResult("schema", False, f"Non-integer ref_answer: {record['ref_answer']}")
    return CheckResult("schema", True, "ok")


def check_data_first(
    data_path: str | Path,
    png_path: str | Path,
    expected_data_sha256: str,
) -> CheckResult:
    dp, pp = Path(data_path), Path(png_path)
    if not dp.exists() or not pp.exists():
        return CheckResult("data_first", False, "Missing data JSON or PNG")
    if dp.stat().st_mtime_ns > pp.stat().st_mtime_ns:
        return CheckResult("data_first", False, "JSON mtime > PNG mtime")
    actual = sha256_file(str(dp))
    if actual != expected_data_sha256:
        return CheckResult("data_first", False, "data JSON sha256 mismatch")
    return CheckResult("data_first", True, f"sha={actual[:12]}")


def check_two_solvers_and_witness(
    data_dict: dict[str, Any],
    clean_png_path: str | Path,
    skill: str,
    params: dict[str, Any],
    ref_answer: str,
) -> CheckResult:
    try:
        ind_ans = solve_independent(data_dict, skill, params)
    except Exception as exc:
        return CheckResult("two_solvers", False, f"solve_independent failed: {exc}")
    if ind_ans != ref_answer:
        return CheckResult("two_solvers", False, f"independent={ind_ans!r} != truth={ref_answer!r}")
    try:
        pix_ans, _ = solve_from_pixels(clean_png_path, skill, params)
    except Exception as exc:
        return CheckResult("two_solvers", False, f"pixel_witness failed: {exc}")
    if pix_ans != ref_answer:
        return CheckResult("two_solvers", False, f"pixel_witness={pix_ans!r} != truth={ref_answer!r}")
    return CheckResult("two_solvers", True, f"truth=ind=pixel={ref_answer}")


def _hex_to_rgb(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], dtype=np.int16)


def check_render_matches_data(
    scene: WarehouseSceneSpec,
    clean_png_path: str | Path,
    probe_points: list[dict[str, Any]],
) -> CheckResult:
    rgb = np.asarray(Image.open(clean_png_path).convert("RGB"), dtype=np.int16)
    h, w, _ = rgb.shape
    if w != CANVAS_W or h != CANVAS_H:
        return CheckResult("render_matches_data", False, f"Unexpected size {w}x{h}")
    pal = THEMES.get(scene.theme, THEMES["warehouse_light"])
    rack_rgb = _hex_to_rgb(pal["rack_fill"])
    ink_rgb = _hex_to_rgb(pal["ink"])
    chev_rgb = _hex_to_rgb(pal["chevron_fill"])

    for p in probe_points:
        px, py = int(p["px"]), int(p["py"])
        if not (0 <= px < w and 0 <= py < h):
            return CheckResult("render_matches_data", False, f"Probe OOB ({px},{py})")
        sample = rgb[py, px]
        if p["kind"] == "rack":
            if float(np.linalg.norm(sample - rack_rgb)) > 48.0:
                return CheckResult("render_matches_data", False, f"Rack mismatch at ({px},{py})")
        elif p["kind"] == "compass_tip":
            if float(np.linalg.norm(sample - ink_rgb)) > 48.0:
                return CheckResult("render_matches_data", False, f"Compass tip mismatch at ({px},{py})")
        elif p["kind"] == "chevron":
            if float(np.linalg.norm(sample - chev_rgb)) > 55.0:
                return CheckResult("render_matches_data", False, f"Chevron mismatch at ({px},{py})")
    return CheckResult("render_matches_data", True, f"probed={len(probe_points)}")


def check_legibility(render_meta: RenderMetadata) -> CheckResult:
    boxes = render_meta.text_bboxes
    for tb in boxes:
        if tb["height_px"] < 8.0:
            return CheckResult("legibility", False, f"Text too small: {tb['id']} h={tb['height_px']}")
        if tb["x0"] < -2.0 or tb["y0"] < -2.0 or tb["x1"] > CANVAS_W + 2.0 or tb["y1"] > CANVAS_H + 2.0:
            return CheckResult("legibility", False, f"Text clipped edge: {tb['id']}")

    for i in range(len(boxes)):
        a = boxes[i]
        for j in range(i + 1, len(boxes)):
            b = boxes[j]
            ox = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])
            oy = min(a["y1"], b["y1"]) - max(a["y0"], b["y0"])
            if ox > 2.0 and oy > 2.0:
                return CheckResult("legibility", False, f"Text overlap {a['id']} vs {b['id']}")
    return CheckResult("legibility", True, f"texts={len(boxes)}")


def check_answer_not_in_question(
    question: str,
    ref_answer: str,
    skill: str,
    answer_type: str,
) -> CheckResult:
    ans = ref_answer.strip()
    if answer_type == "yes_no" or skill in ("rotated_compass_exit", "barrier_impact"):
        return CheckResult("answer_not_in_question", True, "discrete_non_leak")
    if answer_type == "integer":
        if re.search(rf"(?<![\w-]){re.escape(ans)}(?![\w-])", question):
            return CheckResult("answer_not_in_question", False, f"Integer answer {ans} leaked")
        return CheckResult("answer_not_in_question", True, "ok")
    if ans in question:
        return CheckResult("answer_not_in_question", False, f"Answer {ans!r} leaked")
    return CheckResult("answer_not_in_question", True, "ok")


def check_twin_and_dedup(
    bundle: TaskBundle,
    twin_counterpart: TaskBundle | None,
    png_path: str | Path,
    seen_hashes: list[tuple[str, int]],
) -> tuple[CheckResult, int]:
    cur_hash = compute_dhash64(png_path)
    if bundle.variant == "base":
        for prev_id, ph in seen_hashes:
            dist = hamming_distance64(cur_hash, ph)
            if dist <= 3:
                return CheckResult("twin_and_dedup", False, f"Near-dup dHash dist={dist} with {prev_id}"), cur_hash
    if twin_counterpart is not None:
        if bundle.question != twin_counterpart.question:
            return CheckResult("twin_and_dedup", False, "Twin question mismatch"), cur_hash
        if bundle.ref_answer == twin_counterpart.ref_answer:
            return CheckResult("twin_and_dedup", False, f"Twin answer did not flip ({bundle.ref_answer})"), cur_hash
    return CheckResult("twin_and_dedup", True, f"dhash={cur_hash:016x}"), cur_hash


def check_reproducible(
    bundle: TaskBundle,
    original_data_sha256: str,
    original_png: str | Path,
    tmp_dir: str | Path,
) -> CheckResult:
    rebuilt = generate_task_family_bundle(
        seed=bundle.seed,
        tier=bundle.tier,
        skill=bundle.skill,
        include_twin=True,
        nuisance_kind=bundle.nuisance_kind if bundle.variant.startswith("nuisance") else None,
    )
    match = [b for b in rebuilt if b.task_id == bundle.task_id]
    if not match:
        return CheckResult("reproducible", False, f"Rebuild did not yield {bundle.task_id}")
    rb = match[0]
    if sha256_bytes(canonical_json_bytes(rb.scene.to_dict())) != original_data_sha256:
        return CheckResult("reproducible", False, "Rebuilt scene JSON sha256 mismatch")
    tmp_png = Path(tmp_dir) / f"recheck_{bundle.task_id}.png"
    render_scene(rb.scene, tmp_png, nuisance_kind=rb.nuisance_kind)
    arr_o = np.asarray(Image.open(original_png).convert("RGB"))
    arr_n = np.asarray(Image.open(tmp_png).convert("RGB"))
    if arr_o.shape != arr_n.shape or not np.array_equal(arr_o, arr_n):
        return CheckResult("reproducible", False, "Rebuilt pixel array differs")
    return CheckResult("reproducible", True, "exact_pixel_match")


def validate_task_record(
    record: dict[str, Any],
    bundle: TaskBundle,
    render_meta: RenderMetadata,
    clean_png_path: str | Path,
    twin_counterpart: TaskBundle | None,
    seen_hashes: list[tuple[str, int]],
    check_repro: bool = False,
    tmp_dir: str | Path | None = None,
) -> tuple[TaskValidationReport, int]:
    data_dict = bundle.scene.to_dict()
    checks = [
        check_schema(record),
        check_data_first(record["data_path"], record["image"], record["data_sha256"]),
        check_two_solvers_and_witness(data_dict, clean_png_path, bundle.skill, bundle.params, bundle.ref_answer),
        check_render_matches_data(bundle.scene, clean_png_path, render_meta.probe_points),
        check_legibility(render_meta),
        check_answer_not_in_question(bundle.question, bundle.ref_answer, bundle.skill, bundle.answer_type),
    ]
    twin_chk, dhash = check_twin_and_dedup(bundle, twin_counterpart, record["image"], seen_hashes)
    checks.append(twin_chk)
    if check_repro and tmp_dir is not None:
        checks.append(check_reproducible(bundle, record["data_sha256"], record["image"], tmp_dir))
    else:
        checks.append(CheckResult("reproducible", True, "deferred_to_batch_sample"))
    return TaskValidationReport(task_id=bundle.task_id, passed=all(c.passed for c in checks), checks=checks), dhash
