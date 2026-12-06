# WarehouseRoute — Industrial AMR Floor-Plan & Safety Routing Benchmark

**Status:** Standalone Candidate A (Gate 1 Validated — `100%` Pixel Witness & Mutation Self-Test; archived sibling to Gate 2 winner `piping_flow/`).

`WarehouseRoute` is a completely self-contained, seeded Track 2 Visual Task Factory for autonomous mobile robot (AMR) aisle navigation, hazard avoidance, rotated-compass egress, and metric scale calibration on realistic CAD floor plans (ISO 3691-4 / ANSI MH16.1 / OSHA 1910.176).

## Quick Start

```bash
pip install -r requirements.txt
pytest -v
python -m validate.selftest --count 25 --out evidence/selftest.json
python -m factory.cli generate --seed 3026 --count 10 --tiers 1,2,3 --include-twins --include-nuisance --out tasks/pilot
python -m factory.cli rebuild-check --seed 101 --count 5
python -m factory.export --tasks tasks/pilot/tasks.jsonl --out product/sample_pack
python -m validate.audit --root . --out evidence/pilot_audit.txt
```

## Five Orthogonal Visual Skills

1. `shortest_legal_steps` — Minimum orthogonal aisle steps respecting dark storage racks, red `X` hazard cones, and one-way floor chevrons (planted shortcut decoy ignores chevrons/hazards).
2. `rotated_compass_exit` — 8-point true compass direction (`N..NW`) from a zone to the nearest legally reachable emergency exit **relative to the printed North orientation arrow** (`0° / 90° / 180° / 270°`), defeating page-up bias.
3. `scale_distance_m` — Exact AMR travel distance in meters calibrated visually against the printed right-panel `SCALE BAR (METERS)` (`labelled`, `end_only`, or `half_unlabelled`).
4. `multi_stop_feasibility` — Chained waypoint sequence (`ST -> B1 -> B2 -> DK`) feasibility (`YES/NO`) under a battery range budget in meters.
5. `barrier_impact` — Identifies which pick bin (`B1`, `B2`, `B3`, or `NONE`) becomes isolated if checkpoint `C1` closes.

## Verified Evidence Summary (Pilot Bundle)

- **Pytest:** `16/16 PASSED` (`evidence/pytest.txt`).
- **Mutation Self-Test (`validate/selftest.py`):** `25/25` clean PNG pixel-witness agreement (`100.0%`), **`150/150` (`100.0%`)** adversarial corruptions caught across `erase_hazard`, `add_fake_rack`, `flip_chevron`, `rotate_compass`, `corrupt_scale_bar`, and `swap_markers` (`0` missed examples).
- **Deterministic Rebuild (`factory.cli rebuild-check`):** `10/10` tasks checked, `0` data SHA diffs, `0` image SHA diffs (`exact_byte_reproducible: true`).
- **Pilot Eval (`google:gemini-3.5-flash-lite`, `n=25` tasks / `65` calls):**
  - `C0` Blind: `35.0%` (`7/20`) | `C1` Visual: `32.0%` overall (`8/25`), `25.0%` matched (`5/20`) | `C3` Oracle-Perception Text: `45.0%` (`9/20`, `+20.0pp` perception gap `C3 - C1`).
  - Counterfactual Twins (`n=10` pairs): `0.0%` pair accuracy, `60.0%` collapse rate, `40.0%` visual sensitivity.
  - Monotonic Tier Curve (`C1`): Tier 1 `40.0%` -> Tier 2 `28.57%` -> Tier 3 `25.0%`.
- **Zero-Drift Claims Audit (`validate/audit.py`):** `AUDIT PASSED: True` (`FAILURES: []`, `0` SHA mismatches).

## Repository Layout

- `gen/`: CAD scene schema, deterministic sampler & twin generator (`layout.py`), primary NetworkX + independent NumPy wavefront solvers (`solver.py`), Matplotlib `Agg` CAD renderer (`renderer.py`).
- `validate/`: Zero-JSON pixel-only grid/compass/chevron/scale witness (`witness.py`), 8-check validation gauntlet (`checks.py`), 6-mutator self-test (`selftest.py`), advisory review (`review.py`), zero-drift audit (`audit.py`).
- `eval/`: Strict parser & error taxonomy (`scoring.py`), causal `C0/C1/C3` + prior metrics (`baselines.py`), metamorphic invariance (`invariance.py`), HTML/MD report generator (`report.py`), API eval runner (`api_eval.py`), `redlite` adapter (`redlite_adapter.py`).
- `factory/` & `export/`: Seeded dataset runner (`runner.py`), CLI (`cli.py`), RL/SFT vendor pack exporter (`exporter.py`).
- `notebooks/`: Kaggle GPU open-weight evaluator (`kaggle_open_models.py`) and Kaggle Benchmarks SDK frontier runner (`kaggle_frontier_benchmark.py`).
