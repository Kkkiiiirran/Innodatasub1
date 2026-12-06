# End-to-End Video Walkthrough Script (3–4 Minutes)

## Scene 1 — Problem & 7-Dimension Setup (0:00 – 0:40)
- **Show:** `README.md` + pinned `repos/click` (`8.5.1` / `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).
- **Commands:**
  ```powershell
  git -C repos/click rev-parse HEAD
  python -m pytest -q tests/unit
  ```

## Scene 2 — `prepare` & `recheck` with Zero API Spend (0:40 – 1:30)
- **Show:** `prepare` output (AST+PageRank seams, cached coverage map across Click modules, seeded 5-cell `Subsystem × Behavior Shape` matrix) and `recheck` zero-LLM-call local verification (structure, `harbor lint`, hygiene, grounding, mechanical lexical `fairness_gate`, `feature_absent_gate`, Jaccard diversity).
- **Commands:**
  ```powershell
  python -m task_factory.cli prepare --seed 1
  python -m task_factory.cli recheck
  python -m task_factory.cli usage
  ```

## Scene 3 — Live Harbor `nop` (0.0) & `oracle` (1.0) on Coverage-Mapped Slices (1:30 – 2:30)
- **Show:** One generated task folder (`instruction.md`, `task.toml`, `environment/Dockerfile`, `solution/solve.sh`, `tests/pass_to_pass.json` slice, `tests/reward.py`) and live Harbor grading.
- **Commands:**
  ```powershell
  harbor lint runs/click_8_5_1/tasks/<task_slug>
  harbor run -p runs/click_8_5_1/tasks/<task_slug> -a nop -k 1 -o runs/click_8_5_1/evidence/demo_check -y
  harbor run -p runs/click_8_5_1/tasks/<task_slug> -a oracle -k 1 -o runs/click_8_5_1/evidence/demo_check -y
  ```

## Scene 4 — Jury Difficulty, Diversity, AST Mutation & 5×5 Matrix (2:30 – 3:30)
- **Show:** `runs/click_8_5_1/evidence/report.html`, `diversity.md`, and `pipeline_run.json` highlighting:
  - Weak-juror solve rate (`k=3`) + deepening trajectory
  - Coverage-mapped P2P regression slices + regression traps
  - `5 / 5` `fairness_gate` + `nop=0.0` / `oracle=1.0` + `first_pass_yield`
  - AST mutation kill rates + `5×5` orthogonality diagonal + pairwise Jaccard diversity
  - `$0.00` free-tier spend + token/wall-time telemetry.
