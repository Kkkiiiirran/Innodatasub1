# Track 1 (Coding Task Factory) — Deep GitHub Research & Architecture Breakdown

This document breaks down **Innodata AI Hackathon — Track 1: Coding Task Factory** into five engineering subsystems, maps each subsystem to real GitHub repositories (both direct hackathon submissions and broader open-source/research pipelines), and extracts concrete implementation patterns, edge cases, and lessons you can apply directly.

> **Target Spec Summary:** Clone **one** designated repository (`pallets/click`, `colinhacks/zod`, or `open-source-parsers/jsoncpp`) at a clean pinned baseline commit (`base_commit` recorded as a 40-char SHA in `task.toml`), generate **5 substantively different new feature tasks** (no bug fixes, no rewording/renaming clones), package each in **Harbor `0.25.x`** format, and verify inside Docker that `harbor run -a nop` scores **`0.0`** and `harbor run -a oracle` scores **`1.0`** (with mutation testing strongly recommended).

---

## How Track 1 Splits into 5 Engineering Parts

```text
[1. Repo Intake, Static Map & Feature Ideation]
   └─► Pin commit, verify green baseline, mine AST/import seams, pick 5 orthogonal features
          │
          ▼
[2. Spec, Reference Patch & Test Synthesis (Zero-Leakage)]
   └─► Generate instruction.md, isolated feature tests, fail_to_pass/pass_to_pass, solve.sh
          │
          ▼
[3. Container Environment & Harbor v0.25.x Packaging]
   └─► Build reproducible Dockerfile, task.toml, reward parser, Harbor lint compliance
          │
          ▼
[4. Validation Matrix, Mutation Testing & Anti-Cheat Gating]
   └─► RED/GREEN/REGRESSION gates, stability, AST/LLM mutants, N×N orthogonality, anti-gaming
          │
          ▼
[5. End-to-End Pipeline Orchestrator, Resumability & Evidence UI]
   └─► State machine / SQLite ledger, repair loops, saved Harbor logs, HTML/web report
```

---

## Part 1: Repository Intake, Static Analysis & Meaningful Feature Ideation

### What Part 1 Must Solve
1. Verify a clean upstream checkout at a pinned 40-char commit and ensure the existing test suite passes 100% before synthesizing anything.
2. Understand *where* in the codebase new features naturally fit without blindly prompting an LLM over giant raw files.
3. Propose **5 genuinely distinct feature tasks** (differing in behavior, API surface, and rules—not trivial variations) that **do not already exist upstream** and belong to feature-addition rather than bug-fixing.

### Relevant GitHub Repositories

| Repo | Category | Core Technique |
|---|---|---|
| [`Aider-AI/aider`](https://github.com/Aider-AI/aider/blob/main/aider/repomap.py) | Context compression / AST mapping | **Tree-sitter + Personalized PageRank** (`repomap.py`): parses definitions (`def`) and references (`ref`), builds a weighted `referencer -> definer` graph, runs PageRank, and binary-searches a token budget. |
| [`serendipity-sws/agentmap`](https://github.com/serendipity-sws/agentmap) | TS/JS repo mapping (relevant if targeting `zod`) | Uses `ts-morph` instead of tree-sitter to build a TypeScript file-level import/re-export graph + PageRank symbol ranking (~98% context token savings). |
| [`LiberCoders/FeatureBench`](https://github.com/LiberCoders/FeatureBench) | Feature-level task benchmark & factory | ICLR 2026 framework + **Universal Coding Data Factory** (`fb discover`, `fb build`, `fb generate --adapter featurebench`). Explicitly targets multi-file *feature development* rather than bug fixing, with Gold-closure validation and environment abstraction. |
| [`THU-Agent/FeatBench`](https://github.com/TsinghuaISE/FeatBench) | Feature-level task collection | Mines releases and PRs to construct feature-addition prompts **strictly stripped of code hints/signatures** so agents must infer architecture from natural language alone. |
| [`ZJU-CTAG/NoCode-bench`](https://github.com/ZJU-CTAG/NoCode-bench) | Documentation-driven feature addition (`Doc2Feat-bench`) | Frames feature tasks as documentation/specification updates paired with code + tests, plus an automated **leakage masking step** (`mask_auto.py`) and entity augmentation. |
| [`Hambaobao/SWE-Flow`](https://github.com/Hambaobao/SWE-Flow) | Test-driven incremental task synthesis | Builds a **Runtime Dependency Graph (RDG)** by tracing pytest (`SWE-Flow-Trace`) to understand which modules/functions depend on which, then generates incremental TDD schedules and specs. |
| [`shivangsaxena1011/Innodata-AI-Hackathon`](https://github.com/shivangsaxena1011/Innodata-AI-Hackathon) | Direct Hackathon Track 1 (`CodeForge AI`) | Combines `tree-sitter` AST parsing + PageRank symbol ranking to discover **high fan-in, low-churn extension seams** in `pallets/click`, paired with behavioral archetypes (State Machine, Policy, Business Rule). |
| [`loktrishal-05/CodeKiln`](https://github.com/loktrishal-05/CodeKiln) | Direct Hackathon Track 1 (`CodeKiln`) | Deterministic **Python import graph + slot planner** across 5 categories and 3 difficulty tiers (`L1–L3`), filtered by a **diversity guard** (rejects candidates with symbol/file overlap $\ge 0.4$) *before* spending any LLM tokens. |

### Key Engineering Lessons for Part 1
- **Rank extension seams before calling an LLM:** Aider's `repomap.py` pattern (`tree-sitter` defs/refs $\rightarrow$ `networkx.pagerank`) gives your planner an exact architectural map of `click` (e.g., `Parameter`, `ParamType`, `Option`, `Command`, `Context`, `HelpFormatter`, `CliRunner`) in under a second with zero LLM cost.
- **Force diversity deterministically in the planner:** Don't ask an LLM "give me 5 features" in one free-form prompt—they often cluster on similar option flags or the same file. Follow `CodeKiln`'s slot/category matrix + overlap threshold or `CodeForge AI`'s **archetype pairing** (e.g., 1 parameter type, 1 parser/validation rule, 1 CLI formatting/help feature, 1 context/state feature, 1 testing/runner utility).
- **Avoid code-hint leakage in `instruction.md`:** `FeatBench` and `NoCode-bench` show why feature specs should specify **observable behavior and public contracts** cleanly, without pasting internal helper names or implementation steps. (Note: for automated eval reliability, do still specify exact public parameter/class names, exceptions, and CLI behaviors so unambiguous automated tests can verify them.)

---

## Part 2: Automated Spec, Reference Patch & Test Synthesis (Without Leakage)

### What Part 2 Must Solve
1. Generate three coupled artifacts from a candidate feature idea:
   - `instruction.md` (the only file visible to the evaluated agent)
   - `solution/solve.sh` + reference patch (used by `oracle`)
   - `tests/` (new `fail_to_pass` feature tests + `pass_to_pass` existing regression list)
2. Ensure **no circular overfitting** (tests shouldn't just mirror private lines of the reference patch) and **no syntax/diff breakage** when applying patches to the repo.

### Relevant GitHub Repositories

| Repo | Category | Core Technique |
|---|---|---|
| [`abundant-ai/SWE-gen`](https://github.com/abundant-ai/swe-gen) | PR-to-Harbor generator | Separates `fix.patch` (excludes tests/CI) from `tests/` (copied at runtime, never left in the agent workspace), and runs a multi-turn **analyze & iterate** loop until `nop=0.0` and `oracle=1.0`. *(Uses historical bug PRs—for Track 1 you replace PR reversal with forward feature synthesis.)* |
| [`CortexLM/swe-forge`](https://github.com/CortexLM/swe-forge) | End-to-end SWE task forge | Separates `patch.diff`, `test_patch.diff`, and `tests/`, runs structured LLM outputs + difficulty scoring (`0.0–1.0`, rejects `< 0.25` trivial tasks), and validates that exported test paths in `fail_to_pass` actually match files on disk (PR #11). |
| [`DeepSoftwareAnalytics/swe-factory`](https://github.com/DeepSoftwareAnalytics/swe-factory) | Multi-agent SWE builder (`SWE-Builder`) | Splits synthesis/setup into specialized roles (**Repository Explorer**, **Environment Manager**, **Test Manager**, **Test Analyst**) backed by a reusable memory pool. |
| [`Tencent-Hunyuan/AutoCodeBenchmark`](https://github.com/Tencent-Hunyuan/AutoCodeBenchmark) | LLM-sandbox co-generation (`AutoCodeGen`) | Uses **LLM-sandbox execution interaction** to iteratively refine inputs and verify expected outputs inside a sandboxed runner, separating `demo_test_func` vs `full_test_func`. |
| [`shivangsaxena1011/Innodata-AI-Hackathon`](https://github.com/shivangsaxena1011/Innodata-AI-Hackathon) | Direct Hackathon Track 1 (`CodeForge AI`) | **Contract-first + Dual-Path Isolated Generation:** Step A emits a strict Interface Contract (signatures, types, error semantics). Then **Model Turn A** writes hidden tests from `instruction + contract` only, and **Model Turn B** writes the patch from `instruction + contract` only—neither sees the other! |
| [`loktrishal-05/CodeKiln`](https://github.com/loktrishal-05/CodeKiln) | Direct Hackathon Track 1 (`CodeKiln`) | **Structured Edit Builder + RTM + Blind-Reader Lint:** Instead of asking the LLM for raw unified diffs (which frequently fail line numbers/hunks), the LLM emits structured anchored edits (`edits.py` builds the real `git diff` from files on disk), enforces a **Requirements Traceability Matrix (RTM)** linking instruction requirements $\rightarrow$ tests, runs AST syntax/symbol-shadowing checks (`_check_python_edits`), and checks `instruction.md` with a blind reader before Docker runs. |

### Key Engineering Lessons for Part 2
- **Never trust raw LLM unified diffs:** LLMs constantly hallucinate hunk line counts and context lines. Use structured search-and-replace or AST/symbol-anchored edits and generate the `reference.diff` programmatically with `git diff` (then verify with `git apply --check`).
- **Catch duplicate method / symbol shadowing statically:** `CodeKiln`'s validation report (`docs/VALIDATION.md`) documented a real bug where LLM `insert_after` edits added a second `__init__` or `update` method onto Click classes (`OptionParser`, `CompletionItem`, `ProgressBar`), silently overwriting the original! Adding an AST check that counts definitions per class/module catches this in milliseconds before building a Docker container.
- **Put new feature tests in a brand-new standalone test file (`tests/feature/test_<slug>.py`):** Never append new tests to an existing Click test file! If an existing file imports a newly added symbol at module top-level, running the regression suite on the unpatched baseline (`nop`) crashes collection (`STATE_A` failure). Keep feature tests isolated under `tests/feature/` and copy them into `/app/tests/` only at verification time.
- **Dual-path isolation + Blind-reader check:** Generating tests and solution independently from an explicit interface contract (or validating `instruction.md` with a separate "blind reader" pass that asks whether every tested edge case is actually stated in `instruction.md`) prevents underspecified instructions and brittle assertions.

---

## Part 3: Containerized Sandbox & Harbor `0.25.x` Packaging

### What Part 3 Must Solve
1. Build a deterministic, offline-capable `environment/Dockerfile` pinned to the exact 40-char `base_commit`.
2. Emit valid **Harbor `0.25.x`** task folders (`instruction.md`, `task.toml`, `environment/Dockerfile`, `solution/solve.sh`, `tests/test.sh`, `tests/fail_to_pass.json`, `tests/pass_to_pass.json`).
3. Compute the exact Innodata reward in `/logs/verifier/reward.txt` (`0.0` if any `pass_to_pass` test fails; otherwise `passed_f2p / total_f2p`), handling `ImportError` / missing symbols gracefully on `nop`.
4. Pass `harbor lint` and support the chosen repository's language and test runner (`click`/pytest, `zod`/vitest, or `jsoncpp`/ctest).

### Relevant GitHub Repositories

| Repo | Category | Core Technique |
|---|---|---|
| [`harbor-framework/harbor`](https://github.com/harbor-framework/harbor) | Official Harbor `0.25.x` runtime | Defines `task.toml` (`schema_version = "1.4"`), `harbor lint` rules (`tests/unit/test_lint.py`), `nop` and `oracle` agents, `separate` vs `shared` verifier sandboxes, and `.harborignore`. |
| [`harbor-framework/harbor-cookbook`](https://github.com/harbor-framework/harbor-cookbook) | Official Harbor recipes | Reference examples for `simple-task`, `multi-reward`, `dns-blacklisting`, `skills`, and `multi-step`. |
| [`harbor-framework/adapters`](https://github.com/harbor-framework/adapters) & [FeatBench PR #1218](https://github.com/harbor-framework/harbor/pull/1218) | Harbor benchmark adapters | Shows exact Harbor task-generation patterns for converting benchmarks (including `FeatBench` and `Multi-SWE-bench`) into Harbor directory bundles. |
| [`harbor-tau-wt/harbor-take-home` (`multi-swe-bench` adapter)](https://github.com/harbor-tau-wt/harbor-take-home/blob/32974416/adapters/multi-swe-bench/README.md) | Multi-language Harbor adapter | Demonstrates adapting C, C++, TypeScript, JavaScript, Go, Rust, and Java repositories into Harbor (`RUN -> TEST -> FIX` phases + language-specific log parsers). |
| [`SWE-bench/SWE-smith`](https://github.com/swe-bench/swe-smith) & [`SWE-smith-envs`](https://github.com/SWE-bench/SWE-smith-envs) | Multi-language SWE Docker ledger | Maintains reproducible Docker environment specs and repository profiles across Python (50k), TS (5k), JS (6k), and C++ (5k). |
| [`multi-swe-bench/multi-swe-bench`](https://github.com/multi-swe-bench/multi-swe-bench/) | Multi-language SWE harness | Reference patterns for running C/C++ (`cmake`/`ctest`) and TypeScript (`pnpm`/`vitest`) test suites inside Docker and parsing test outputs. |
| [`bytedance/Repo2Run`](https://github.com/bytedance/Repo2Run/) | Automated Dockerfile synthesis (NeurIPS 2025) | LLM agent inside Docker that resolves Python version + dependency conflicts automatically to produce an error-free `Dockerfile`. |
| [`JetBrains-Research/EnvBench`](https://github.com/JetBrains-Research/EnvBench) | Environment setup benchmark | Benchmarks automated build/env configuration across 994 Python/JVM repos and highlights static/compile failure modes. |
| [`bearlike/bundlebench`](https://github.com/bearlike/bundlebench) & [`yatharthk2/taskbundle`](https://github.com/yatharthk2/taskbundle) | Schema-validated SWE bundle formats | Clean blueprints for strict manifest validation (`task.json`), JUnit XML extraction across frameworks (`pytest`, `vitest`, `ctest`), hermetic `--network none` execution, and verifying the `fail_to_pass` / `pass_to_pass` transition before accepting a task. |

### Repository-Specific Docker & Runner Lessons (`click` vs `jsoncpp` vs `zod`)

From inspecting real implementations (`CodeKiln/docs/VALIDATION.md`, `innodata-task-factory`, `Multi-SWE-bench`):

1. **`pallets/click` (Python / `pytest`) — Highest reliability**
   - Install `git` and **`less`** in `Dockerfile` (Click's pager tests require a real `pager`/`less` binary on `PATH` and fail in bare `python:3.12-slim` without it!).
   - Install the package in editable mode (`pip install --no-cache-dir -e . pytest==8.4.1`) so edits made by an agent in `/app/src/click/` take effect immediately, and pin `pytest` version so `harbor lint` (`unpinned-python-dependency`) stays happy.
   - **Important `nop` scoring trap:** When a feature adds a new function/class/module, `pytest --junitxml` on `nop` can emit an `ERROR` collection line (`ERROR tests/test_x.py - ImportError`) instead of individual test failure lines. Make sure your reward parser (`reward.py`) maps collection-failed `fail_to_pass` files to `"failed"` (scoring `0.0`) rather than crashing with a `null` reward!

2. **`open-source-parsers/jsoncpp` (C++ / `cmake` + `ctest`) — Feasible, needs CTest adapter**
   - Feature tests written as standalone `.cpp` files (`/app/tests/feature/*.cpp`) are **not** automatically compiled by upstream `CMakeLists.txt`. Your `test.sh` must compile them against `/app/include` and `libjsoncpp*.a`, run them, and parse their output separately or emit a second JUnit XML.
   - `ctest --output-junit` sets `classname == name == test_name`, so bare test IDs in `fail_to_pass.json` need matching against both `name` and `f"{classname}::{name}"`.

3. **`colinhacks/zod` (TypeScript / `pnpm` + `vitest`) — Watch out for upstream toolchain trap**
   - Recent `zod` v4 commits (`d40c3299...`) set `"packageManager": "nub@0.8.3"` in `package.json` alongside `pnpm-lock.yaml` and `"workspaces"` without `pnpm-workspace.yaml`, causing `corepack` / `pnpm install --frozen-lockfile` to fail inside Docker (`CodeKiln` documented blocking on this). If targeting `zod`, test the pinned commit's `pnpm install && pnpm build && pnpm test` inside Docker **first** (e.g., choose a stable v3 release tag before `nub`, or verify the exact lockfile/build chain before writing any factory code).

---

## Part 4: Validation Gates, Mutation Testing & Anti-Cheat Gating

### What Part 4 Must Solve
1. Enforce the Innodata validation matrix automatically (`nop` $\rightarrow 0.0$, `oracle` $\rightarrow 1.0$, zero regression failures, zero `null` container crashes).
2. Prove the generated feature tests are **non-vacuous** using **mutation testing** (explicitly "strongly recommended" in the hackathon guide).
3. Prove the 5 tasks are **mutually orthogonal** (Task $i$'s patch should not accidentally satisfy Task $j$'s tests) and **non-flaky** across repeated runs.
4. Harden containers against agent reward hacking / test tampering.

### Relevant GitHub Repositories

| Repo | Category | Core Technique |
|---|---|---|
| [`Sunny4Coding/SWE-Mutation`](https://github.com/Sunny4Coding/SWE-Mutation) | Repository-level LLM test-suite evaluation (ACL 2026) | `Locate -> Mutation -> Judge -> Self-Play` framework across 10 languages: uses Tree-sitter + F2P trace localization to generate realistic semantic mutants, filtering out trivial ones and scoring test suites by **VRR** (Verified Reproduction Rate) and **RDR** (Relative Detection Rate). |
| [`k-kammler/testuary`](https://github.com/k-kammler/testuary) | Mutation-guided iterative test synthesis | Generates unit tests with an LLM, measures coverage + surviving mutants (Cosmic-Ray/mutation tools), and loops to ask the LLM for tests killing the survivors, keeping only tests that add coverage or kill a mutant. |
| [`Jott2121/crucible`](https://github.com/Jott2121/crucible) | Adversarial Tester vs Critic loop | **Tester** writes tests $\rightarrow$ **`mutmut`** finds surviving injected defects $\rightarrow$ **Critic** writes targeted tests to kill each named survivor; verdicts are 100% mechanical (`pytest`). |
| [`trbarron/mutation-agent`](https://github.com/trbarron/mutation-agent) | Mutant triage + targeted test repair | Runs rule-based/LLM mutants, uses an LLM to triage cosmetic vs real semantic mutants, bulk pre-filters killed ones, generates tests for survivors, and self-corrects tests using pytest tracebacks. |
| [`myd-0/unleakedtestbench`](https://github.com/myd-0/unleakedtestbench) | Decontaminated test-gen benchmark | Defines iterative $K$-round diversity metrics and **Mut@k** using `Cosmic-Ray` mutation score alongside line/branch coverage. |
| [`harbor-framework/harbor` (Reward Hacking & Lint)](https://github.com/harbor-framework/harbor/blob/main/docs-mintlify/news/reward-hacking.mdx) | Harbor anti-gaming toolkit | Built-in `harbor lint` checks (`agent-image-test-leak`, `shared-verifier`, `unpinned-image`), **separate verifier mode**, deleting stale `reward.txt`/`reward.json` before grading, `.harborignore`, non-root `[agent] user`, and `harbor analyze` for post-run hack flagging. |
| [`PrimeIntellect-ai/research-environments`](https://github.com/PrimeIntellect-ai/research-environments/blob/main/environments/swe/README.md) & [`SWE-Gym/SWE-Gym`](https://github.com/swe-gym/swe-gym) | Sandbox anti-tamper lessons | Highlights the classic **git-history reward hack** (agents running `git log` / `git show` inside the container to inspect future commits or hidden test patches) and fixes it by removing `.git` history / stripping grading scripts from the live container. |

### Key Engineering Lessons for Part 4
- **Strip git history inside `environment/Dockerfile`:** Re-initialize the repo as a **single orphan commit** (`rm -rf .git && git init && git add -A && git commit -m "base <sha>"`). That prevents an evaluated coding agent from inspecting commit logs while still giving your `test.sh` a clean anchor (`git checkout <root-commit> -- tests`) to restore pristine regression tests if grading in shared mode.
- **Keep `tests/` out of the agent image:** Never `COPY tests/` or `COPY solution/` into the `Dockerfile` (`harbor lint` immediately flags `agent-image-test-leak`). Harbor injects `/tests` only during verification. Even better: use `network_mode = "no-network"` in `task.toml` and non-root `[agent] user` (or `verifier.environment_mode = "separate"` if artifact-serializable).
- **Combine two cheap mutation checks (huge judging signal):**
  1. **Diff-scoped AST mutants** on the reference patch only (flip `<`/`<=`, `==`/`!=`, negate `if` conditions, drop validation raises, alter default values, return early). Fast, deterministic, zero LLM cost, and proves your tests catch subtle off-by-one or boundary bugs!
  2. **Semantic wrong solutions** (e.g., stubbing return values, skipping edge cases, hardcoding one test case) — verify all yield reward `< 1.0` (ideally `0.0`).
  3. **Counter-example strengthening** (from `CodeForge AI` & `crucible`): if a mutant survives, feed that exact mutant diff back to the test writer to add a negative test, targeting $\ge 80\%$ kill rate.
- **Run an $N \times N$ Cross-Task Discrimination Matrix:** Run all 5 test suites against all 5 reference patches (`25` combinations). A true 5-task variation yields `1.0` on the diagonal (`i == j`) and `0.0` on every off-diagonal cell (`i != j`).

---

## Part 5: End-to-End Task Factory Orchestrators & Direct Hackathon References

These repositories wire Parts 1–4 together into complete runnable pipelines.

### Direct Innodata Track 1 Hackathon Repos (for benchmarking & architectural study)

| Repo | Approach | Model Needed? | Highlighted Strengths | Notable Gaps / Caveats |
|---|---|---|---|---|
| [`JayDev-27/innodata-task-factory`](https://github.com/JayDev-27/innodata-task-factory) | Deterministic source-scoped Python recipes (no LLM) on Click `8.5.1` | No | Zero-flakiness, clean CLI (`generate`, `check-local`), JUnit XML verifier, partial-reward mutant demo (`0.33`), full saved Docker logs. | Recipes are pre-authored in Python rather than synthesized dynamically for arbitrary new features/repos. |
| [`loktrishal-05/CodeKiln`](https://github.com/loktrishal-05/CodeKiln) | Deterministic planner + LLM proposer + SQLite state-machine ledger + Harbor gate on Click `8.5.1` | Optional/free-tier (`gpt-oss-120b` on Groq, Gemini, or local Ollama) | Best-in-class engineering rigor: resumable SQLite ledger, budget cap, `edits.py` diff builder, blind-reader lint, 7 Harbor trials/task, 20/20 red-team anti-cheat matrix, 5×5 diagonal matrix, multi-model solve benchmark (`gpt-oss-120b` vs `qwen3.8-27b` vs `gpt-oss-20b`), `jsoncpp` adapter validated. | L1/L3 tasks failed gates leaving only L2 tasks; `zod` blocked by `nub`; heavy codebase (73 files). |
| [`shivangsaxena1011/Innodata-AI-Hackathon`](https://github.com/shivangsaxena1011/Innodata-AI-Hackathon) (`CodeForge AI`) | `tree-sitter` + PageRank seam discovery + contract-first dual-path generation + 5 Docker gates on Click | Free-tier Gemini rotation or local Ollama | Cleanest anti-leakage architecture (test generator and patch generator never see each other), AST counter-example test strengthening, 7×7 discrimination matrix, FastAPI dashboard. | README highlights 2 Click tasks + tasks across companion repos (`cachetools`, `shopcart`), whereas Innodata Track 1 strictly requires **5 tasks from one designated repo**. |

### Broader Production & Academic End-to-End Factories

| Repo | Target Format | Key Architectural Takeaway for Our Factory |
|---|---|---|
| [`LiberCoders/FeatureBench`](https://github.com/LiberCoders/FeatureBench) | Adapter-driven (`fb discover -> fb build -> fb generate`) | Cleanest separation between **environment discovery/caching**, **task generation**, and **output format adapters** (could literally output Harbor tasks as one adapter). |
| [`abundant-ai/SWE-gen`](https://github.com/abundant-ai/swe-gen) | Harbor tasks | Battle-tested `swegen validate` (`nop`/`oracle`), `swegen analyze` (classifying `GOOD_SUCCESS` vs `BAD_SUCCESS` cheat vs `BAD_FAILURE` underspecified task), and artifact caching per repo. |
| [`CortexLM/swe-forge`](https://github.com/CortexLM/swe-forge) | SWE workspace bundles | Strong async semaphore concurrency (`deep_sem`, `docker_sem`), complexity gating (`< 0.25` rejected), and strict disk validation of exported test paths. |
| [`DeepSoftwareAnalytics/swe-factory`](https://github.com/DeepSoftwareAnalytics/swe-factory) | SWE-bench / SWE-Gym instances | Multi-agent separation (`Repo Explorer`, `Env Manager`, `Test Manager`, `Test Analyst`) + Environment Memory Pool; cheap fast models (`$0.037–$0.056`/task) still achieve ~42–50% environment build rate. |
| [`R2E-Gym/R2E-Gym`](https://github.com/R2E-Gym/R2E-Gym) | Executable gym environments | Proves you don't need human PRs or issues to build scalable verified execution tasks—and shows hybrid execution + execution-free verifier scaling. |

---

## Master Reference Table: All Discovered GitHub Repositories

| Repository | Track 1 Part(s) | Languages | Docker / Harbor | Primary Pattern to Learn |
|---|---|---|---|---|
| [`harbor-framework/harbor`](https://github.com/harbor-framework/harbor) | 3, 4 | Agnostic | Harbor `0.25.x` | `task.toml`, `harbor lint`, `nop`/`oracle`, separate verifier, `.harborignore` |
| [`harbor-framework/harbor-cookbook`](https://github.com/harbor-framework/harbor-cookbook) | 3 | Agnostic | Harbor | Minimal task recipes, multi-reward, network rules |
| [`harbor-framework/adapters`](https://github.com/harbor-framework/adapters) | 3 | Multi | Harbor | How existing benchmarks map into Harbor task bundles |
| [`harbor-tau-wt/harbor-take-home`](https://github.com/harbor-tau-wt/harbor-take-home/blob/32974416/adapters/multi-swe-bench/README.md) | 3 | C, C++, TS, JS, Go, Rust, Java | Harbor | Multi-language `RUN/TEST/FIX` Harbor adapter |
| [`Aider-AI/aider`](https://github.com/Aider-AI/aider/blob/main/aider/repomap.py) | 1 | Multi (`tree-sitter`) | — | `tree-sitter` defs/refs + Personalized PageRank repo map |
| [`serendipity-sws/agentmap`](https://github.com/serendipity-sws/agentmap) | 1 | TS / JS (`ts-morph`) | — | Fast TS import graph + PageRank (useful if targeting `zod`) |
| [`LiberCoders/FeatureBench`](https://github.com/LiberCoders/FeatureBench) | 1, 2, 5 | Multi | Docker (+ Harbor PR #1218) | Feature-level task spec & Universal Coding Data Factory CLI |
| [`THU-Agent/FeatBench`](https://github.com/TsinghuaISE/FeatBench) | 1, 2 | Python | Docker | Hint-free natural-language feature prompt extraction |
| [`ZJU-CTAG/NoCode-bench`](https://github.com/ZJU-CTAG/NoCode-bench) | 1, 2 | Python | Docker | Doc-driven feature addition + automated leakage masking |
| [`Hambaobao/SWE-Flow`](https://github.com/Hambaobao/SWE-Flow) | 1, 2 | Python | Docker | Runtime Dependency Graph (RDG) for TDD task scheduling |
| [`abundant-ai/SWE-gen`](https://github.com/abundant-ai/swe-gen) | 2, 3, 5 | Multi | Docker + Harbor | `swegen validate` (`nop`/`oracle`), `analyze` trial quality taxonomy |
| [`CortexLM/swe-forge`](https://github.com/CortexLM/swe-forge) | 2, 3, 5 | Multi | Docker | Async Docker semaphores, complexity gate, disk test-path verification |
| [`DeepSoftwareAnalytics/swe-factory`](https://github.com/DeepSoftwareAnalytics/swe-factory) | 2, 3, 5 | Python, Java, JS, TS | Docker | Multi-agent `SWE-Builder` + reusable environment memory pool |
| [`Tencent-Hunyuan/AutoCodeBenchmark`](https://github.com/Tencent-Hunyuan/AutoCodeBenchmark) | 2 | 20+ languages | MultiLanguageSandbox | LLM-sandbox interaction to synthesize & verify test suites |
| [`SWE-bench/SWE-smith`](https://github.com/swe-bench/swe-smith) | 3, 5 | 8 languages (incl. Py, TS, C++) | Docker | Repo-level Docker image caching + synthetic task generation |
| [`multi-swe-bench/multi-swe-bench`](https://github.com/multi-swe-bench/multi-swe-bench/) | 3 | 7 languages (incl. TS, C++) | Docker | Build/test log parsers for `vitest` and `cmake`/`ctest` |
| [`bytedance/Repo2Run`](https://github.com/bytedance/Repo2Run/) | 3 | Python | Docker | Automated Dockerfile conflict resolution loop |
| [`JetBrains-Research/EnvBench`](https://github.com/JetBrains-Research/EnvBench) | 3 | Python, JVM | Docker | Evaluating automated repo build/environment setup |
| [`bearlike/bundlebench`](https://github.com/bearlike/bundlebench) | 3, 4 | Multi | Docker | Strict manifest schema validation + JUnit/script test extraction |
| [`yatharthk2/taskbundle`](https://github.com/yatharthk2/taskbundle) | 3, 4 | Python (+ JUnit others) | Docker | Hermetic `--network none` `fail2pass`/`pass2pass` baseline guardrail |
| [`Sunny4Coding/SWE-Mutation`](https://github.com/Sunny4Coding/SWE-Mutation) | 4 | 10 languages | Docker | `Locate -> Mutation -> Judge -> Self-Play` + VRR/RDR test scoring |
| [`k-kammler/testuary`](https://github.com/k-kammler/testuary) | 4 | Python, Java, C | — | Coverage + mutant-guided iterative LLM test strengthening |
| [`Jott2121/crucible`](https://github.com/Jott2121/crucible) | 4 | Python | — | Tester vs `mutmut` vs Critic mechanical loop |
| [`trbarron/mutation-agent`](https://github.com/trbarron/mutation-agent) | 4 | Python | — | Mutant triage + self-correcting test generation |
| [`myd-0/unleakedtestbench`](https://github.com/myd-0/unleakedtestbench) | 4 | Python | — | Cosmic-Ray `Mut@k` + iterative diversity test eval |
| [`R2E-Gym/R2E-Gym`](https://github.com/R2E-Gym/R2E-Gym) | 5 | Python | Docker | Commit-based synthetic environment curation + hybrid verifiers |
| [`SWE-Gym/SWE-Gym`](https://github.com/swe-gym/swe-gym) | 4, 5 | Python | Docker | History cleanup to prevent git reward hacking |
| [`JayDev-27/innodata-task-factory`](https://github.com/JayDev-27/innodata-task-factory) | 1–5 (Hackathon) | Python (`click`) | Harbor `0.25.0` | Cleanest minimal recipe-driven generator + local & Docker replay |
| [`loktrishal-05/CodeKiln`](https://github.com/loktrishal-05/CodeKiln) | 1–5 (Hackathon) | Py (`click`), C++ (`jsoncpp`) | Harbor `0.25.x` | Gold-standard pipeline state machine, edits builder, red-team, matrix |
| [`shivangsaxena1011/Innodata-AI-Hackathon`](https://github.com/shivangsaxena1011/Innodata-AI-Hackathon) | 1–5 (Hackathon) | Python (`click`) | Harbor | Tree-sitter/PageRank seams, contract-first dual-path, 5-gate validation |

---

## Practical Architecture Blueprint (What to Combine if Building Track 1)

If you decide to build (or refine) a Track 1 pipeline, combining the best ideas across these repos yields a compact, high-scoring design aligned directly with the judging rubric (**25% Implementation/Repeatability, 25% Validity/Validation, 20% Meaningful Variation, 15% Originality, 15% Impact/Clarity**):

1. **Repository & Commit Choice**
   - Pick **`pallets/click`** pinned at release tag **`8.5.1`** (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`). It installs cleanly in seconds (`pip install -e . pytest==8.4.1`), needs only `git` and `less` added to `python:3.12-slim`, and avoids `zod`'s `nub`/`pnpm` lockfile breakage and `jsoncpp`'s CMake build overhead.
   - Verify the exact 40-char SHA via `git rev-parse HEAD` and confirm `git status --porcelain` is empty before running.

2. **Stage 1 — Static Seam Discovery & 5-Slot Planner (Deterministic)**
   - Borrow `aider/repomap.py` + `CodeForge AI`: parse `src/click/*.py` with `ast` (or `tree-sitter`), rank classes/methods by cross-file references (PageRank), and map candidate extension seams to **5 distinct behavioral slots** (e.g., `ParamType` parsing, `Option`/`Parameter` validation, `Group`/`Command` execution/lifecycle, `HelpFormatter` rendering, `CliRunner` testing utilities).
   - Enforce a file/symbol overlap guard so no two tasks touch the same method/behavior.

3. **Stage 2 — Contract-First Dual-Path Synthesis (Zero-Leakage)**
   - Emit an explicit **Interface Contract** JSON (public class/param/method names, types, default values, error classes, CLI exit codes).
   - **Path A (Instruction + Hidden Tests):** Generate `instruction.md` and standalone `tests/feature/test_<slug>.py` from the contract *without seeing the patch*.
   - **Path B (Reference Solution):** Generate structured search/replace edits (not raw unified diffs!) from `instruction.md` + contract *without seeing the tests*; apply in-memory or in a scratch git worktree, run an AST check against duplicate method/symbol shadowing, and export `solution/reference.diff` via `git diff`.
   - Add a **Blind-Reader check** (from `CodeKiln`): ask a clean pass whether `instruction.md` alone specifies every behavior asserted in `test_<slug>.py`.

4. **Stage 3 — Harbor `0.25.x` Package & Anti-Tamper Dockerfile**
   - `environment/Dockerfile`: clone Click at `base_commit`, strip `.git` and create **one orphan initial commit**, install `git`, `less`, and `pip install -e . pytest==8.4.1`. Never copy `tests/` or `solution/` into the image.
   - `task.toml`: set `schema_version = "1.4"`, `base_commit`, `repo`, `license = "BSD-3-Clause"`, `network_mode = "no-network"`, and timeouts under `[verifier]` and `[agent]`.
   - `tests/test.sh` + `tests/reward.py`: reset `/app/tests` to the orphan initial commit (`git checkout` + `git clean`), overlay `/tests/feature/*`, run `pytest -rA`, map any `ImportError` collection failures on `nop` to `"failed"`, and compute `0.0` if any `pass_to_pass` test fails else `passed_f2p / len(f2p)` into `/logs/verifier/reward.txt`.
   - Run `harbor lint <task_dir>` on every generated task!

5. **Stage 4 — Validation Matrix, Mutation Gate & Orthogonality Matrix**
   - **Harbor Matrix:** Run `harbor run -p <task> -a nop -k 1 -o <out> --no-delete -y` (`0.0`) and `harbor run -p <task> -a oracle -k 1 -o <out> --no-delete -y` (`1.0`).
   - **Diff-Scoped AST Mutation Gate:** Generate 5–10 small mutations on `reference.diff` (flipped operators, deleted checks, off-by-one bounds, wrong defaults) and assert the feature tests kill $\ge 80\%$ of them (if any survive, feed the surviving mutant diff to the test generator to harden assertions, per `crucible` / `CodeForge AI`).
   - **5×5 Cross-Task Orthogonality Matrix:** Execute each task's tests against every other task's `reference.diff` to prove `1.0` on the diagonal and `0.0` everywhere else—giving concrete numerical proof of "Meaningful Variation" (20% of the score).
