# Click Track 1 Coding Task Factory

Automated Track 1 feature-development Coding Task Factory for [`pallets/click`](https://github.com/pallets/click) (`8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`), emitting **Harbor `0.25.x`** benchmark task bundles aligned with all **7 judging dimensions** (Reliability, Difficulty, Variation, Fairness, Efficiency, Regression, Reproducibility).

## Architecture Overview (7-Dimension Pipeline)

1. **`prepare` — Repo Intake, Base Health & Coverage Map (`src/task_factory/planner.py`, `src/task_factory/coverage.py`)**:
   - Verifies an unmodified `pallets/click@8.5.1` checkout and ranks AST + PageRank seams.
   - Runs Click's baseline test suite once inside Linux Docker under per-test `coverage` contexts, verifying green base health and caching `.cache/click_coverage.json`.
   - Assigns **5 disjoint cells** across a seeded **2-axis variation matrix** (`Subsystem × Behavior Shape`) so neither module nor reasoning shape repeats.
2. **`generate` — Contract-First Dual-Path Synthesis + Pre-Docker Gates (`src/task_factory/synthesizer.py`, `src/task_factory/gates.py`, `src/task_factory/edits.py`)**:
   - **Generator role** (`openrouter/anthropic/claude-haiku-5.5`; Bedrock Claude blocked by org SCP) synthesizes a 6–9 rule `FeatureContract` requiring cross-feature interactions (`envvar`, `default_map`, `multiple`, `count`, `--help`, `ParameterSource`, lifecycle order).
   - **Path A (isolated from patch):** writes `instruction.md` and standalone pytest suite (`8–14` tests).
   - **Path B (isolated from tests):** generates verbatim anchored edits guarded by AST duplicate-symbol and Click `test_light_imports` checks before emitting a verified `git diff`.
   - **Pre-Docker Local Gates:** runs `hygiene_gate`, `grounding_gate`, mechanical lexical `fairness_gate` (+ automated fairness repair), `feature_absent_gate` (+ `nop`-leak repair), semantic `audit_blind_reader`, and coverage-mapped regression slice selection (`select_regression_slice`, cap `80`).
3. **`validate` — Harbor `0.25.x` Docker Verification (`src/task_factory/packager.py`, `src/task_factory/validator.py`)**:
   - Packages tamper-resistant Harbor `0.25.x` bundles (`task.toml` `1.4`, `environment_mode = "separate"`, orphan-commit `Dockerfile`, `solve.sh`, `test.sh`, `reward.py`).
   - Verifies `harbor lint`, `harbor run -a nop == 0.0`, and `harbor run -a oracle == 1.0`, tracking `first_pass_yield`.
4. **`jury` — Adversarial Solver-in-the-Loop Difficulty Gate (`src/task_factory/jury.py`)**:
   - **Weak juror role** (`openrouter/anthropic/claude-haiku-5.5`) attempts each validated task `k=3` times one-shot from `instruction.md` alone, graded inside Docker.
   - Tasks solved `> 1/3` trigger iterative **deepening** (cross-feature precedence / re-entrant lifecycle ordering) + full gate/Harbor re-validation (`<= 2` rounds), keeping the hardest valid version and harvesting broken-patch **regression traps**.
5. **`mutate`, `matrix`, `diversity`, `report` (`src/task_factory/mutator.py`, `src/task_factory/diversity.py`, `src/task_factory/report.py`)**:
   - Diff-scoped Python AST mutation gate (`>= 80%` kill rate) + counter-example strengthening.
   - `5×5` cross-task orthogonality matrix in Docker (`1.0` diagonal, `0.0` off-diagonal).
   - Pairwise Jaccard variation fingerprinting (`evidence/diversity.md`) across changed symbols, P2P slices, and spec terms.
   - Token, wall-time, free-tier cost (`$0.00` actual + equivalent value), and telemetry reports (`evidence/summary.json`, `evidence/pipeline_run.json`, `evidence/report.html`).

## Quickstart

### Prerequisites
- Python `>= 3.11` (verified on Python `3.12`)
- Docker Desktop running (Linux containers)
- Harbor `0.25.x` on `PATH` (`pip install "harbor==0.25.*"`)
- `git` installed

### Setup

```bash
pip install -e . pytest==8.4.1
harbor --version

# Clone pinned pallets/click 8.5.1 (cf19179e8e2fd54c601378cec9e0d21bb12b6fb1)
git clone https://github.com/pallets/click.git repos/click
git -C repos/click checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
```

Configure `.env` (see `.env.example`). Groq keys are auto-discovered from any of `GROQ_API_KEY`, `Groq_LLM_API_KEY`, `Groq1_LLM_API_KEY`, `Grok2_LLM_API_KEY`, `Groq3_LLM_API_KEY`, `Groq4_LLM_API_KEY` (duplicate values are kept once). Each key gets its own endpoint and quota state, so the factory rotates to the next key when one hits its daily or per-minute limit. `OPENROUTER_API_KEY` is also used. The Gemini key is discovered but currently returns 403 (no free tier on its project), so the factory skips it.

Model roles (current `.env`): `generator` prefers `groq/openai/gpt-oss-120b` (OpenRouter Claude Sonnet/Haiku used when credits allow). `juror` = `openrouter/anthropic/claude-haiku-5.5` (winner-aligned weak solver). Amazon Bedrock Converse is wired in `llm.py`, but this AWS org SCP denies `bedrock:PutUseCaseForModelAccess`, so Claude on Bedrock is unavailable. Keys stay strictly on the host.

## Measured Results

### Haiku jury on existing Harbor packages (`runs/click_8_5_1`)

Source: `runs/click_8_5_1/evidence/summary.json` (remeasured with `openrouter/anthropic/claude-haiku-5.5`, k=3, packages unchanged).

| Task | Haiku solve rate | Notes |
|---|---|---|
| `click-port-range-type` | **3/3** | Too easy under Haiku; deepen candidate |
| `click-option-max-count` | **0/3** | Ship-hard |
| `click-group-fallback-command` | **1/3** | At threshold |
| `click-option-help-groups` | **0/3** | One attempt reward=1.0 but had regression traps (not counted solved) |
| `click-result-json-helpers` | **3/3** | Too easy under Haiku; deepen candidate |

| Metric | Measured |
|---|---|
| Harbor validated | 5/5 |
| Mutation kill (avg) | 0.93 |
| Orthogonality | Clean |
| Diversity max/mean | 0.051 / 0.026 |
| Mean Haiku solve rate | 0.47 |
| Hard tasks (≤1/3) | 3/5 |
| Fairness gate (legacy packages) | 0/5 |
| Regression | Full 2,434 suite on these five |

### Enhanced generation run (`runs/click_claude_s2`, seed=2)

In progress / see that run's `evidence/` after pipeline finishes. Early packages already show **fairness=OK** and coverage-mapped P2P slices (≈59–80), which the legacy five lacked.

Limitations:
- Bedrock Claude remains org-SCP blocked; jury uses OpenRouter Haiku.
- OpenRouter paid balance ran low mid-generation; some synthesis fell back to free Nemotron/Groq.
- Legacy five still need deepen on the two 3/3 tasks for a fully ≤1/3 shipment set.

## Quickstart

### Run the Factory

```bash
# Unit tests
python -m pytest -q tests/unit

# Full 7-dimension end-to-end pipeline
python -m task_factory.cli run-all --seed 1 --force

# Or inspect / run individual stages
python -m task_factory.cli prepare --seed 1
python -m task_factory.cli generate --seed 1
python -m task_factory.cli validate
python -m task_factory.cli jury
python -m task_factory.cli mutate
python -m task_factory.cli matrix
python -m task_factory.cli diversity
python -m task_factory.cli recheck   # Zero-API-call local verification
python -m task_factory.cli usage     # Cost, tokens, wall time, first-pass yield
python -m task_factory.cli report
```

## Project Structure

- `src/task_factory/config.py` — Configuration, free-tier role routing, cost/token table, and run state schemas.
- `src/task_factory/llm.py` — Cached OpenAI-compatible client with generator/juror routing, token/wall-time metering, jittered backoff, and `FACTORY_BUDGET_USD` cap.
- `src/task_factory/planner.py` — Clean git verification, AST+PageRank seam mapper, and seeded 2-axis variation planner.
- `src/task_factory/coverage.py` — Docker per-test coverage map collector and AST-span inverse-frequency regression slice selector.
- `src/task_factory/gates.py` — Mechanical lexical `fairness_gate`, `hygiene_gate`, `grounding_gate`, and local `feature_absent_gate`.
- `src/task_factory/edits.py` — Anchored edit applicator, AST duplicate-symbol/light-import guards, and `git diff` builder.
- `src/task_factory/synthesizer.py` — Contract-first dual-path synthesis, fairness repair, blind-reader audit, mutant strengthening, and task deepening.
- `src/task_factory/packager.py` — Harbor `0.25.x` bundle generator (`task.toml`, `Dockerfile`, `solve.sh`, slice-aware `test.sh`, `reward.py`).
- `src/task_factory/validator.py` — `harbor lint`, `nop`/`oracle` execution, targeted repair loop, and `5×5` orthogonality runner.
- `src/task_factory/jury.py` — Weak-juror solver-in-the-loop measurement, regression-trap harvesting, and adversarial deepening loop.
- `src/task_factory/mutator.py` — Diff-scoped Python AST mutator and single-container Docker mutation runner.
- `src/task_factory/diversity.py` — Pairwise Jaccard similarity profiler and `evidence/diversity.md` generator.
- `src/task_factory/report.py` — Exports `evidence/summary.json`, `evidence/pipeline_run.json`, and 7-dimension `evidence/report.html`.
- `src/task_factory/cli.py` — Resumable Typer CLI (`prepare`, `plan`, `generate`, `validate`, `jury`, `mutate`, `matrix`, `diversity`, `recheck`, `usage`, `report`, `run-all`).
