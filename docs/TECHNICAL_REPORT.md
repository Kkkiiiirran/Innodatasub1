# Technical Report: Track 1 Coding Task Factory (`pallets/click` 8.5.1)

## 1. Problem & 7-Dimension Rubric Alignment

This project implements an automated **Track 1 Feature-Development Coding Task Factory** targeting [`pallets/click`](https://github.com/pallets/click) pinned at clean release tag **`8.5.1`** (commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, `BSD-3-Clause`), emitting **Harbor `0.25.x`** packages aligned across all 7 judging dimensions:

1. **Reliability:** Pre-Docker local gates (`hygiene`, `grounding`, `fairness`, `feature_absent`) + Harbor `lint`/`nop=0.0`/`oracle=1.0` + traceback-aware repair + `first_pass_yield` tracking + jittered backoff & `FACTORY_BUDGET_USD` soft cap.
2. **Difficulty:** Free-tier **solver-in-the-loop jury** (`src/task_factory/jury.py`) measuring weak-model (`k=3` one-shot) solve rate inside Docker and deepening tasks exceeding `1/3` solve rate (`<= 2` rounds) while preserving the hardest valid version.
3. **Variation:** Seeded **2-axis variation planner** (`Subsystem × Behavior Shape`) + pairwise **Jaccard diversity measurement** (`src/task_factory/diversity.py`) + **`5×5` cross-task Docker orthogonality matrix**.
4. **Fairness:** Mechanical lexical **`fairness_gate`** (`src/task_factory/gates.py`) verifying every asserted error token and Click kwarg appears in `instruction.md`, test inputs, or Click's vocabulary, paired with semantic blind-reader audit.
5. **Efficiency:** Role-routed **100% free-tier endpoints** (`$0.00` actual spend) with live + cache-hit token accounting, wall-time telemetry, commercial-equivalent valuation, and `evidence/pipeline_run.json`.
6. **Regression:** Per-test Linux Docker **coverage map** (`src/task_factory/coverage.py`) selecting AST-span inverse-frequency regression slices (`cap = 80`) plus jury-discovered regression traps.
7. **Reproducibility:** Seeded planning (`--seed`), pinned `base_commit`, digest-pinned `python:3.12-slim` Dockerfiles, zero-LLM `recheck` CLI verification, and recorded environment versions.

## 2. Explicit Declaration of Models and Tools Used

- **Free-Tier Role Split (`src/task_factory/config.py`, `src/task_factory/llm.py`):**
  - **Generator Role:** `groq/openai/gpt-oss-120b` (fallback `openrouter/nvidia/nemotron-3-ultra-550b-a55b:free`, `google-gemini/gemini-3-flash-preview`, `groq/qwen/qwen3.8-27b`).
  - **Weak Juror Role:** `groq/qwen/qwen3.8-27b` (alt `google-gemini/gemini-3-flash-preview`).
- **Tools & Environment:** Harbor `0.25.0`, Docker Desktop (`python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`), Python `3.12`, `pytest==8.4.1`, `coverage`, `pydantic`, `typer`, `openai`.

## 3. End-to-End Pipeline Architecture

```
prepare (planner.py + coverage.py)
  └─ Clean 40-char SHA check -> AST+PageRank seams -> Docker full-suite base health + per-test coverage map -> 2-axis plan
generate (synthesizer.py + edits.py + gates.py + coverage.py)
  └─ 6-9 rule contract -> Path A (spec+tests) / Path B (anchored edits) -> hygiene/grounding/fairness/feature-absent -> blind audit -> coverage slice
validate (packager.py + validator.py)
  └─ Harbor 0.25.x bundle -> harbor lint -> nop (0.0) & oracle (1.0) + targeted repair -> first_pass tracking
jury (jury.py + synthesizer.py)
  └─ Weak juror k=3 one-shot in Docker -> deepen (>1/3) + re-validate (<=2 rounds, keep hardest valid) + regression traps
mutate + matrix + diversity + report (mutator.py + validator.py + diversity.py + report.py)
  └─ Diff-scoped AST mutants (>=80%) -> 5x5 orthogonality -> Jaccard diversity.md -> summary.json + pipeline_run.json + report.html
```

## 4. Measured Validation & Evidence

*(Populated directly from `runs/click_8_5_1/evidence/summary.json`, `pipeline_run.json`, and `diversity.md` after pipeline execution.)*
