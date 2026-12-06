# Track 1 Submission Copy (7-Dimension Coding Task Factory)

## Brief about the Idea
Build an automated, 100% free-tier **Track 1 Coding Task Factory** that transforms a pinned open-source repository (`pallets/click@8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) into 5 valid, fair, diverse, and difficulty-measured **Harbor `0.25.x`** feature-development tasks using coverage-mapped regression slices, mechanical fairness gating, diff-scoped AST mutation testing, and an adversarial solver-in-the-loop difficulty jury.

## Opportunity & USP (Aligned with the 7-Dimension Rubric)
- **Difficulty measured inside the loop (`jury.py`):** Rather than merely claiming tasks are hard, a weak free-tier juror attempts every task `k=3` times one-shot inside Docker from `instruction.md` alone; solvable tasks (`> 1/3`) are iteratively deepened with cross-feature precedence and lifecycle interactions and re-validated (`<= 2` rounds), while broken juror attempts contribute regression traps.
- **Coverage-mapped regression slices (`coverage.py`):** Captures a Docker per-test coverage map once at `prepare` and selects an AST-span inverse-frequency regression slice (`<= 80` targeted tests + `test_light_imports`) per task rather than bluntly dumping all 2,434 tests.
- **Mechanical + semantic fairness (`gates.py`, `synthesizer.py`):** Combines AST-based lexical fairness checks (every asserted token/kwarg traced to `instruction.md`, test inputs, or Click vocabulary) with a blind-reader audit and strict Path A / Path B dual-path isolation.
- **Two-axis variation + dual diversity proofs (`planner.py`, `diversity.py`, `validator.py`):** Guarantees 5 distinct `Subsystem × Behavior Shape` cells, quantifies pairwise Jaccard overlap (`diversity.md`), and verifies a `5×5` Docker cross-task orthogonality matrix (`1.0` diagonal, `0.0` off-diagonal).
- **Zero-cost efficiency with real telemetry (`llm.py`, `report.py`):** Routes generation (`groq/openai/gpt-oss-120b`) and weak-juror evaluation (`groq/qwen/qwen3.8-27b`) across free-tier OpenAI-compatible endpoints with cache-hit token recovery, wall-time accounting, jittered rate-limit backoff, `FACTORY_BUDGET_USD` cap, and `pipeline_run.json`.

## Process Flow
`prepare (Base Health + Per-Test Coverage Map + Seeded 2-Axis Plan)` → `generate (Dual-Path Synthesis + Mechanical Fairness/Absent Gates + Coverage Slice)` → `validate (Harbor Lint + nop=0.0 / oracle=1.0 + First-Pass Yield)` → `jury (Weak-Model k=3 Solve Rate + Adversarial Deepening)` → `mutate (Diff-Scoped AST Mutants >= 80%)` → `matrix (5x5 Orthogonality)` → `diversity (Jaccard Fingerprint)` → `report (summary.json + pipeline_run.json + diversity.md + report.html)`.

## Technologies Used
- **Pipeline & Analysis:** Python `3.12`, `typer`, `pydantic`, `ast`, `coverage`, `pytest==8.4.1`, `git`
- **Container Grading:** Docker Desktop (`python:3.12-slim` pinned by SHA-256 digest) and **Harbor `0.25.0`** (`harbor lint`, `harbor run`)
- **Free-Tier Role-Routed LLMs:** Groq (`openai/gpt-oss-120b` generator, `qwen/qwen3.8-27b` weak juror), Google Gemini (`gemini-3-flash-preview`), OpenRouter (`nvidia/nemotron-3-ultra-550b-a55b:free`)

## Hackathon Deliverables
- Runnable 7-dimension task factory (`src/task_factory/`, `tests/unit/`, `pyproject.toml`, `README.md`)
- 5 inspectable, Harbor `0.25.0`-compliant packages (`runs/click_8_5_1/tasks/`)
- Complete evidence suite: `summary.json`, `pipeline_run.json`, `diversity.md`, `report.html`, and Docker Harbor logs
- Technical report (`docs/TECHNICAL_REPORT.md`) and demo walkthrough script (`docs/DEMO_SCRIPT.md`)
