# PRODUCT_DATASHEET: WarehouseRoute Visual Task Pack

## 1. Motivation & Composition
- **Dataset Name:** `WarehouseRoute` Pilot Verification & RL/SFT Pack (`seed=3026`)
- **Tasks Exported:** `25` (`10` base, `10` counterfactual twins, `3` `nuisance_theme`, `2` `nuisance_jpeg`)
- **Skill Balance:** `5` each across `shortest_legal_steps`, `rotated_compass_exit`, `scale_distance_m`, `multi_stop_feasibility`, `barrier_impact`.
- **Tier Balance:** Tier 1 (`10`), Tier 2 (`7`), Tier 3 (`8`).
- **Artifact Hashes (`product/sample_pack/MANIFEST.json`):**
  - `envs.jsonl` (`25` RL environments): `sha256:0bb7f75fe3025ed39077a8f7a9917f1e16d3dc9cd58dc41d936bb217038326dc`
  - `sft.jsonl` (`25` verified step-by-step CoT traces): `sha256:e8d60269f19ba08a88e905a60e7c4bcaf631470c705ec649fde7d44945bb174c`
  - `verifier.py` (standalone trap-aware reward verifier): `sha256:3cf4abc5f15e6b62c04c55d8a07df711b61330a5c38b69614cfa466e8745c2c3`

## 2. Validation & Integrity Guarantees
- **8-Check Gauntlet:** `100%` of records pass `schema`, `data_first`, `two_solvers` (NetworkX == NumPy wavefront == zero-JSON pixel witness), `render_matches_data`, `legibility`, `answer_not_in_question`, `twin_and_dedup`, and `reproducible`.
- **Mutation Self-Test (`evidence/selftest.json`):** `25/25` clean witness agreement; `150/150` (`100.0%`) mutations caught across all 6 mutators (`0` missed examples).
- **Zero-Drift Claims Audit (`evidence/pilot_audit.txt`):** `AUDIT PASSED: True`, `0` SHA mismatches, `0` metric drift across `65` scored evaluation responses.

## 3. Known Limitations & Intended Use
- Intended for diagnostic VLM spatial/compass/scale evaluation and verified RL/SFT training on synthetic warehouse CAD schematics.
- `C0` blind baseline reached `35.0%` on the 20-item pilot slice because binary `YES/NO` feasibility (`multi_stop_feasibility`) can be guessed at `50%` chance; always evaluate paired counterfactual twins (`twin_pair_accuracy`) alongside single-item accuracy.
