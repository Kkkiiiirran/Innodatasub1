"""Tests for WarehouseRoute RL/SFT exporter and trap-aware reward verifier."""

import json
from pathlib import Path

from export.exporter import export_product_pack
from factory.runner import build_dataset


def test_rl_sft_export_and_trap_shaping(tmp_path: Path) -> None:
    build_dataset(tmp_path / "bundle", seed=505, base_count=5, tiers=(1, 2, 3), include_twins=True, include_nuisance=False, repro_sample=0)
    man = export_product_pack(tmp_path / "bundle/tasks.jsonl", tmp_path / "pack")
    assert man["envs_count"] == man["sft_count"] >= 10
    ns: dict = {}
    exec((tmp_path / "pack/verifier.py").read_text(encoding="utf-8"), ns)
    reward = ns["reward"]

    envs = [json.loads(l) for l in (tmp_path / "pack/envs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    for e in envs:
        assert reward(e, f"FINAL ANSWER: {e['reward_spec']['ref_answer']}", shaped=False) == 1.0
        for d in e["reward_spec"]["decoy_answers"]:
            assert reward(e, f"FINAL ANSWER: {d}", shaped=True) == 0.0
