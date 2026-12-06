"""Tests for WarehouseRoute 100% mutation self-test and zero-drift SHA tamper detection."""

from pathlib import Path

from factory.runner import build_dataset
from validate.audit import audit_package
from validate.selftest import run_mutation_selftest


def test_mutation_selftest_catches_100_percent(tmp_path: Path) -> None:
    rep = run_mutation_selftest(count=10, out_json=tmp_path / "selftest.json")
    assert rep["clean_witness_agreed"] == rep["clean_tasks"] == 10
    assert rep["mutations_caught"] == rep["total_mutations"]
    assert rep["detection_rate"] == 1.0


def test_audit_catches_tampered_png(tmp_path: Path) -> None:
    build_dataset(tmp_path / "bundle", seed=808, base_count=2, tiers=(1, 2), include_twins=True, include_nuisance=False, repro_sample=0)
    st_p = tmp_path / "selftest.json"
    run_mutation_selftest(count=5, out_json=st_p)
    aud_ok = audit_package(
        root=tmp_path,
        tasks_rel="bundle/tasks.jsonl",
        manifest_rel="bundle/manifest.json",
        selftest_rel="selftest.json",
    )
    assert aud_ok["passed"]

    imgs = list((tmp_path / "bundle/images").glob("*.png"))
    imgs[0].write_bytes(imgs[0].read_bytes() + b"\x00")
    aud_bad = audit_package(
        root=tmp_path,
        tasks_rel="bundle/tasks.jsonl",
        manifest_rel="bundle/manifest.json",
        selftest_rel="selftest.json",
    )
    assert not aud_bad["passed"]
    assert any("SHA-256" in f for f in aud_bad["failures"])
