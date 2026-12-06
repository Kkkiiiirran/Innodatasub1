"""Tests for WarehouseRoute strict scorer, causal C0/C1/C3 report, redlite adapter, and audit."""

import json
from pathlib import Path

from eval.redlite_adapter import export_redlite_bundle
from eval.report import generate_reports
from eval.scoring import score_response
from factory.runner import build_dataset
from validate.audit import audit_package
from validate.selftest import run_mutation_selftest


def test_strict_scorer_hedges_and_taxonomy() -> None:
    assert score_response("Steps=12\nFINAL ANSWER: 12 meters", "12", "integer")["correct"]
    assert score_response("FINAL ANSWER: 10 or 12", "12", "integer")["error_type"] == "unparsed"
    assert score_response("FINAL ANSWER: 4", "12", "integer", decoy_answers=["4"])["error_type"] == "planted_decoy"
    assert score_response("FINAL ANSWER: 11", "12", "integer")["error_type"] == "off_by_one"
    assert score_response("FINAL ANSWER: NW", "NW", "mcq")["correct"]
    assert score_response("FINAL ANSWER: B02", "B2", "mcq")["correct"]


def test_causal_report_redlite_and_audit(tmp_path: Path) -> None:
    build_dataset(tmp_path / "bundle", seed=707, base_count=3, tiers=(1, 2, 3), include_twins=True, include_nuisance=False, repro_sample=0)
    tasks_p = tmp_path / "bundle/tasks.jsonl"
    tasks = [json.loads(l) for l in tasks_p.read_text(encoding="utf-8").splitlines() if l.strip()]
    resp_p = tmp_path / "results/responses.jsonl"
    resp_p.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for t in tasks:
        rows.append({"model": "mock", "task_id": t["task_id"], "condition": "C0", "status": "ok", "response": "FINAL ANSWER: 0", "finish_reason": "stop", "error": ""})
        rows.append({"model": "mock", "task_id": t["task_id"], "condition": "C1", "status": "ok", "response": f"FINAL ANSWER: {t['ref_answer']}", "finish_reason": "stop", "error": ""})
        rows.append({"model": "mock", "task_id": t["task_id"], "condition": "C3", "status": "ok", "response": f"FINAL ANSWER: {t['ref_answer']}", "finish_reason": "stop", "error": ""})
    resp_p.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    rep = generate_reports(tasks_p, resp_p, tmp_path / "results")
    assert rep["causal_by_model"]["mock"]["c1_visual_matched_c0_acc"] == 1.0
    assert rep["causal_by_model"]["mock"]["twin_pair_accuracy"] == 1.0

    rl = export_redlite_bundle(tasks_p, resp_p, tmp_path / "redlite")
    assert rl["dataset_records"] == len(tasks)
    assert rl["run_records"] == len(rows)

    run_mutation_selftest(count=5, out_json=tmp_path / "selftest.json")
    aud = audit_package(
        root=tmp_path,
        tasks_rel="bundle/tasks.jsonl",
        manifest_rel="bundle/manifest.json",
        selftest_rel="selftest.json",
        responses_rel="results/responses.jsonl",
        report_rel="results/report.json",
    )
    assert aud["passed"]
