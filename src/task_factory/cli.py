"""Typer CLI entry point for the Track 1 Coding Task Factory."""

from __future__ import annotations

import json
import platform
import shutil
import subprocess
import time
from pathlib import Path
from typing import Optional

import typer

from task_factory.config import (
    DEFAULT_BASE_COMMIT,
    DEFAULT_LICENSE,
    DEFAULT_REPO_URL,
    CandidateTask,
    FactoryRunState,
    LLMSettings,
    TaskStatus,
)
from task_factory.coverage import build_coverage_map, select_regression_slice
from task_factory.diversity import measure_diversity, write_diversity_report
from task_factory.gates import (
    build_click_vocab,
    fairness_gate,
    feature_absent_gate,
    grounding_gate,
    hygiene_gate,
)
from task_factory.jury import jury_and_deepen_task
from task_factory.llm import CachedLLMClient
from task_factory.packager import package_task
from task_factory.planner import (
    build_ast_repo_map,
    plan_five_slots,
)
from task_factory.report import write_evidence_reports
from task_factory.synthesizer import (
    audit_blind_reader,
    propose_feature_contract,
    repair_for_fairness,
    repair_tests_on_nop_leak,
    synthesize_instruction_and_tests,
    synthesize_solution_edits,
)
from task_factory.validator import (
    run_harbor_lint,
    run_mutation_gate_and_strengthen,
    run_orthogonality_matrix,
    validate_and_repair_task,
)

app = typer.Typer(
    name="task-factory",
    help="Automated Track 1 Feature-Development Coding Task Factory for pallets/click 8.5.1.",
    add_completion=False,
)


def _state_path(run_dir: Path) -> Path:
    return run_dir / "state.json"


def _load_state(run_dir: Path) -> FactoryRunState:
    sp = _state_path(run_dir)
    if sp.exists():
        return FactoryRunState.model_validate_json(sp.read_text(encoding="utf-8"))
    return FactoryRunState()


def _save_state(run_dir: Path, state: FactoryRunState) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    _state_path(run_dir).write_text(state.model_dump_json(indent=2), encoding="utf-8")


def _merge_llm_usage(state: FactoryRunState, llm: CachedLLMClient) -> None:
    state.llm_usage.api_calls += llm.usage.api_calls
    state.llm_usage.cache_hits += llm.usage.cache_hits
    state.llm_usage.prompt_tokens += llm.usage.prompt_tokens
    state.llm_usage.completion_tokens += llm.usage.completion_tokens
    state.llm_usage.cached_prompt_tokens += llm.usage.cached_prompt_tokens
    state.llm_usage.cached_completion_tokens += llm.usage.cached_completion_tokens
    state.llm_usage.est_cost_usd = round(state.llm_usage.est_cost_usd + llm.usage.est_cost_usd, 6)
    state.llm_usage.equiv_cost_usd = round(state.llm_usage.equiv_cost_usd + llm.usage.equiv_cost_usd, 6)
    state.llm_usage.wall_time_sec = round(state.llm_usage.wall_time_sec + llm.usage.wall_time_sec, 3)
    for m in llm.usage.models_used:
        if m not in state.llm_usage.models_used:
            state.llm_usage.models_used.append(m)
    if state.llm_usage.models_used:
        state.llm_model = ", ".join(state.llm_usage.models_used)


def _apply_task_delta(task: CandidateTask, llm: CachedLLMClient, snap, extra_wall: float = 0.0) -> None:
    delta = llm.delta_usage(snap)
    task.api_calls += int(delta["api_calls"])
    task.cache_hits += int(delta["cache_hits"])
    task.prompt_tokens += int(delta["prompt_tokens"])
    task.completion_tokens += int(delta["completion_tokens"])
    task.est_cost_usd = round(task.est_cost_usd + float(delta["est_cost_usd"]), 6)
    task.equiv_cost_usd = round(task.equiv_cost_usd + float(delta["equiv_cost_usd"]), 6)
    task.wall_time_sec = round(task.wall_time_sec + float(delta["wall_time_sec"]) + extra_wall, 3)


def _make_llm(env_file: Optional[Path], cache_dir: Path) -> CachedLLMClient:
    settings = LLMSettings.from_env(env_file)
    return CachedLLMClient(settings=settings, cache_dir=cache_dir)


def _collect_env_versions() -> dict[str, str]:
    versions: dict[str, str] = {"python": platform.python_version()}
    for tool, args in (("docker", ["docker", "--version"]), ("harbor", ["harbor", "--version"])):
        try:
            proc = subprocess.run(args, capture_output=True, text=True, timeout=10)
            if proc.returncode == 0:
                versions[tool] = (proc.stdout or proc.stderr).strip().splitlines()[0]
        except Exception:
            pass
    return versions


def _load_coverage_data(cache_dir: Path, force: bool = False) -> dict:
    cov_path = cache_dir / "click_coverage.json"
    data = build_coverage_map(
        repo_url=DEFAULT_REPO_URL,
        base_commit=DEFAULT_BASE_COMMIT,
        cache_path=cov_path,
        force=force,
    )
    # Keep legacy click_p2p.json in sync
    p2p_path = cache_dir / "click_p2p.json"
    p2p_path.parent.mkdir(parents=True, exist_ok=True)
    p2p_path.write_text(
        json.dumps(
            {
                "repo_url": DEFAULT_REPO_URL,
                "base_commit": DEFAULT_BASE_COMMIT,
                "count": len(data.get("pass_to_pass") or []),
                "pass_to_pass": data.get("pass_to_pass") or [],
            },
            indent=1,
        ),
        encoding="utf-8",
    )
    return data


def _prepare_impl(repo_path: Path, run_dir: Path, cache_dir: Path, seed: int, force_cov: bool) -> None:
    repo_map = build_ast_repo_map(repo_path, expected_sha=DEFAULT_BASE_COMMIT)
    typer.echo(f"[prepare] Verified {repo_map.commit_sha} across {len(repo_map.file_ranks)} Click modules.")
    top_ranked = sorted(repo_map.file_ranks.items(), key=lambda kv: kv[1], reverse=True)[:5]
    typer.echo(f"[prepare] Top PageRank seams: {', '.join(f'{k} ({v:.3f})' for k, v in top_ranked)}")

    cov_data = _load_coverage_data(cache_dir, force=force_cov)
    p2p_ids = cov_data.get("pass_to_pass") or []
    cov_files = len(cov_data.get("line_to_tests") or {})
    typer.echo(
        f"[prepare] Base health green: {len(p2p_ids)} tests; "
        f"per-test coverage mapped across {cov_files} Click source files."
    )

    state = _load_state(run_dir)
    state.seed = seed
    state.base_health_passed = bool(cov_data.get("base_health_passed"))
    state.coverage_map_path = str(cache_dir / "click_coverage.json")
    state.pass_to_pass_ids = p2p_ids
    state.environment_versions = _collect_env_versions()
    _save_state(run_dir, state)

    typer.echo(f"[prepare] 2-axis variation plan (seed={seed}):")
    for slot in plan_five_slots(seed=seed):
        typer.echo(
            f"  - {slot.slot_id}: {slot.archetype} x {slot.behavior_shape} -> {slot.target_files}"
        )


@app.command()
def prepare(
    repo_path: Path = typer.Option(Path("repos/click"), help="Clean pallets/click@8.5.1 git checkout."),
    run_dir: Path = typer.Option(Path("runs/click_8_5_1"), help="Factory output workspace."),
    cache_dir: Path = typer.Option(Path(".cache"), help="Cache directory for LLM and coverage map."),
    seed: int = typer.Option(1, help="Seed for 2-axis subsystem x behavior_shape variation planner."),
    force_cov: bool = typer.Option(False, help="Re-run base health + per-test coverage map inside Docker."),
) -> None:
    """Verify baseline Click 8.5.1, rank AST+PageRank seams, build per-test coverage map, and plan 5 cells."""
    _prepare_impl(repo_path=repo_path, run_dir=run_dir, cache_dir=cache_dir, seed=seed, force_cov=force_cov)


@app.command()
def plan(
    repo_path: Path = typer.Option(Path("repos/click"), help="Clean pallets/click@8.5.1 git checkout."),
    run_dir: Path = typer.Option(Path("runs/click_8_5_1"), help="Factory output workspace."),
    cache_dir: Path = typer.Option(Path(".cache"), help="Cache directory for LLM and coverage map."),
    seed: int = typer.Option(1, help="Seed for 2-axis subsystem x behavior_shape variation planner."),
    force_p2p: bool = typer.Option(False, help="Re-run baseline pytest + coverage map inside Docker."),
) -> None:
    """Alias for `prepare`: verify baseline, collect coverage map, and show 2-axis seeded plan."""
    _prepare_impl(repo_path=repo_path, run_dir=run_dir, cache_dir=cache_dir, seed=seed, force_cov=force_p2p)


@app.command()
def generate(
    repo_path: Path = typer.Option(Path("repos/click"), help="Clean pallets/click@8.5.1 git checkout."),
    run_dir: Path = typer.Option(Path("runs/click_8_5_1"), help="Factory output workspace."),
    cache_dir: Path = typer.Option(Path(".cache"), help="Cache directory."),
    env_file: Optional[Path] = typer.Option(Path(".env"), help="Optional .env file with LLM keys."),
    seed: int = typer.Option(1, help="Seed for 2-axis variation planner."),
    limit: int = typer.Option(5, min=1, max=5, help="Number of slots to synthesize (default 5)."),
    force: bool = typer.Option(False, help="Regenerate tasks already in state.json."),
    reset: bool = typer.Option(False, help="Clear prior state.json tasks and tasks/ directory before generating."),
) -> None:
    """Synthesize 2-axis contracts, dual-path tests/edits, run fairness+absent gates, select coverage slices, and package."""
    state = _load_state(run_dir)
    if reset:
        state.tasks = {}
        state.orthogonality_matrix = {}
        state.diversity_pairs = []
        state.diversity_max_similarity = None
        state.diversity_mean_similarity = None
        tasks_dir_path = run_dir / "tasks"
        if tasks_dir_path.exists():
            shutil.rmtree(tasks_dir_path, ignore_errors=True)
        jobs_dir_path = run_dir / "evidence" / "harbor_jobs"
        if jobs_dir_path.exists():
            shutil.rmtree(jobs_dir_path, ignore_errors=True)

    cov_data = _load_coverage_data(cache_dir, force=False)
    state.pass_to_pass_ids = cov_data.get("pass_to_pass") or state.pass_to_pass_ids
    state.base_health_passed = bool(cov_data.get("base_health_passed", state.base_health_passed))
    state.coverage_map_path = str(cache_dir / "click_coverage.json")
    state.seed = seed
    if not state.environment_versions:
        state.environment_versions = _collect_env_versions()

    repo_map = build_ast_repo_map(repo_path, expected_sha=DEFAULT_BASE_COMMIT)
    click_vocab = build_click_vocab(repo_path)
    llm = _make_llm(env_file, cache_dir / "llm")
    state.llm_model = llm.settings.model
    state.llm_provider = llm.settings.provider_label
    state.generator_model = llm.settings.generator_model
    state.juror_model = llm.settings.juror_model

    slots = plan_five_slots(seed=seed)[:limit]
    tasks_out_dir = run_dir / "tasks"

    for slot in slots:
        existing = next((t for t in state.tasks.values() if t.slot_id == slot.slot_id), None)
        if existing and not force and existing.reference_diff:
            typer.echo(f"[generate] Skipping already synthesized slot {slot.slot_id} ({existing.slug})")
            continue

        # Remove previous task for this slot when regenerating so state & tasks/ never accumulate stale slots
        if existing:
            old_dir = tasks_out_dir / existing.slug
            if old_dir.exists():
                shutil.rmtree(old_dir, ignore_errors=True)
            state.tasks.pop(existing.slug, None)

        prior_contracts = [t.contract for t in state.tasks.values() if t.contract is not None]
        typer.echo(f"[generate] Synthesizing {slot.slot_id} ({slot.archetype} x {slot.behavior_shape})...")

        t0 = time.monotonic()
        snap = llm.snapshot_usage()

        contract = propose_feature_contract(llm, repo_map, slot, prior_contracts)
        if any(t.slug == contract.slug and t.slot_id != slot.slot_id for t in state.tasks.values()):
            contract.slug = f"{contract.slug}-{slot.slot_id.split('_')[1]}"

        instruction_md, test_filename, test_code, f2p_ids = synthesize_instruction_and_tests(llm, contract)
        edits, diff_text = synthesize_solution_edits(llm, repo_path, contract, instruction_md, slot)

        # Mechanical local pre-Docker gates: hygiene, grounding, fairness, feature_absent
        hyg_ok, hyg_issues = hygiene_gate(instruction_md, diff_text)
        gnd_ok, _ = grounding_gate(diff_text)

        fair_ok, unstated = fairness_gate(instruction_md, test_code, click_vocab)
        for f_try in range(2):
            if fair_ok:
                break
            typer.echo(f"  [fairness] {contract.slug}: repairing unstated items {unstated[:6]}...")
            instruction_md, test_code, f2p_ids = repair_for_fairness(
                llm=llm,
                contract=contract,
                instruction_md=instruction_md,
                test_filename=test_filename,
                test_code=test_code,
                unstated_words=unstated,
                attempt=f_try + 1,
            )
            fair_ok, unstated = fairness_gate(instruction_md, test_code, click_vocab)

        abs_ok, abs_failed, abs_total, passing_nids = feature_absent_gate(
            repo_path, test_code, test_filename, min_tests=6
        )
        for a_try in range(2):
            if not passing_nids:
                break
            typer.echo(f"  [feature-absent] {contract.slug}: fixing {len(passing_nids)} baseline-passing tests...")
            test_code, f2p_ids = repair_tests_on_nop_leak(
                llm=llm,
                contract=contract,
                instruction_md=instruction_md,
                test_filename=test_filename,
                current_test_code=test_code,
                baseline_passing_node_ids=passing_nids,
                attempt=a_try + 1,
            )
            abs_ok, abs_failed, abs_total, passing_nids = feature_absent_gate(
                repo_path, test_code, test_filename, min_tests=6
            )
            fair_ok, unstated = fairness_gate(instruction_md, test_code, click_vocab)

        audit_ok, audit_notes, audited_instruction = audit_blind_reader(
            llm, instruction_md, test_code, contract.slug
        )
        hyg_ok, _ = hygiene_gate(audited_instruction, diff_text)
        fair_ok, unstated = fairness_gate(audited_instruction, test_code, click_vocab)

        p2p_slice = select_regression_slice(
            coverage_data=cov_data,
            repo_path=repo_path,
            reference_diff=diff_text,
            cap=80,
        )

        task = CandidateTask(
            slug=contract.slug,
            slot_id=slot.slot_id,
            archetype=slot.archetype,
            behavior_shape=slot.behavior_shape,
            status=TaskStatus.EDITS_VERIFIED,
            contract=contract,
            instruction_md=audited_instruction,
            test_filename=test_filename,
            test_code=test_code,
            fail_to_pass=f2p_ids,
            pass_to_pass_ids=p2p_slice,
            pass_to_pass_count=len(p2p_slice),
            edits=edits,
            reference_diff=diff_text,
            hygiene_ok=hyg_ok,
            grounding_ok=gnd_ok,
            fairness_ok=fair_ok,
            fairness_unstated=unstated,
            feature_absent_ok=abs_ok,
            feature_absent_failed=abs_failed,
            blind_audit_passed=audit_ok,
            blind_audit_notes=audit_notes,
        )
        _apply_task_delta(task, llm, snap, extra_wall=time.monotonic() - t0)
        package_task(
            task,
            tasks_out_dir,
            pass_to_pass_ids=p2p_slice,
            repo_url=DEFAULT_REPO_URL,
            base_commit=DEFAULT_BASE_COMMIT,
            license_name=DEFAULT_LICENSE,
        )
        task.status = TaskStatus.PACKAGED

        state.tasks[task.slug] = task
        _save_state(run_dir, state)
        typer.echo(
            f"[generate] Packaged {task.slug}: {len(task.fail_to_pass)} F2P, "
            f"{task.pass_to_pass_count} P2P slice, fairness={'OK' if fair_ok else unstated[:4]}, "
            f"absent={abs_failed}/{abs_total}, blind={'OK' if audit_ok else 'REVISED'}."
        )

    _merge_llm_usage(state, llm)
    _save_state(run_dir, state)


@app.command()
def validate(
    repo_path: Path = typer.Option(Path("repos/click"), help="Clean pallets/click@8.5.1 git checkout."),
    run_dir: Path = typer.Option(Path("runs/click_8_5_1"), help="Factory output workspace."),
    cache_dir: Path = typer.Option(Path(".cache"), help="Cache directory."),
    env_file: Optional[Path] = typer.Option(Path(".env"), help="Optional .env file with LLM keys."),
    force: bool = typer.Option(False, help="Re-run Harbor validation even if already HARBOR_PASSED."),
) -> None:
    """Run harbor lint, harbor run -a nop (0.0), and harbor run -a oracle (1.0) with targeted repair."""
    state = _load_state(run_dir)
    if not state.tasks:
        raise typer.BadParameter(f"No synthesized tasks found in {run_dir}. Run `generate` first.")

    llm = _make_llm(env_file, cache_dir / "llm")
    slot_by_id = {s.slot_id: s for s in plan_five_slots(seed=state.seed)}
    jobs_root = run_dir / "evidence" / "harbor_jobs"
    tasks_out_dir = run_dir / "tasks"
    click_vocab = build_click_vocab(repo_path)

    for slug, task in list(state.tasks.items()):
        if (
            not force
            and task.harbor_lint_ok
            and task.nop_reward == 0.0
            and task.oracle_reward == 1.0
        ):
            typer.echo(f"[validate] {slug} already validated (nop=0.0, oracle=1.0).")
            continue

        typer.echo(f"[validate] Running Harbor lint + nop + oracle on {slug}...")
        t0 = time.monotonic()
        snap = llm.snapshot_usage()
        updated = validate_and_repair_task(
            task=task,
            slot=slot_by_id[task.slot_id],
            llm=llm,
            repo_path=repo_path,
            tasks_out_dir=tasks_out_dir,
            jobs_root=jobs_root,
            pass_to_pass_ids=task.pass_to_pass_ids or state.pass_to_pass_ids,
        )
        updated.fairness_ok, updated.fairness_unstated = fairness_gate(
            updated.instruction_md, updated.test_code, click_vocab
        )
        _apply_task_delta(updated, llm, snap, extra_wall=time.monotonic() - t0)
        state.tasks[slug] = updated
        _save_state(run_dir, state)
        typer.echo(
            f"[validate] {slug}: lint={updated.harbor_lint_ok}, "
            f"nop={updated.nop_reward}, oracle={updated.oracle_reward}, "
            f"first_pass={updated.first_pass}, repairs={updated.repair_attempts}"
        )

    tasks_list = list(state.tasks.values())
    state.first_pass_yield = (
        round(sum(1 for t in tasks_list if t.first_pass) / len(tasks_list), 4) if tasks_list else 0.0
    )
    _merge_llm_usage(state, llm)
    _save_state(run_dir, state)


@app.command()
def jury(
    repo_path: Path = typer.Option(Path("repos/click"), help="Clean pallets/click@8.5.1 git checkout."),
    run_dir: Path = typer.Option(Path("runs/click_8_5_1"), help="Factory output workspace."),
    cache_dir: Path = typer.Option(Path(".cache"), help="Cache directory."),
    env_file: Optional[Path] = typer.Option(Path(".env"), help="Optional .env file with LLM keys."),
    k: int = typer.Option(3, min=1, max=5, help="Weak juror one-shot attempts per round."),
    max_rounds: int = typer.Option(2, min=0, max=3, help="Max deepening rounds when juror exceeds threshold."),
    threshold: float = typer.Option(0.34, help="Maximum acceptable solve rate before deepening (default 1/3)."),
    force: bool = typer.Option(False, help="Re-run jury even if already measured."),
) -> None:
    """Measure task difficulty with weak juror model (k=3 one-shot) and deepen solvable tasks."""
    state = _load_state(run_dir)
    if not state.tasks:
        raise typer.BadParameter(f"No tasks found in {run_dir}. Run `generate` + `validate` first.")

    llm = _make_llm(env_file, cache_dir / "llm")
    state.generator_model = llm.settings.generator_model
    state.juror_model = llm.settings.juror_model
    cov_data = _load_coverage_data(cache_dir, force=False)
    click_vocab = build_click_vocab(repo_path)
    slot_by_id = {s.slot_id: s for s in plan_five_slots(seed=state.seed)}
    jobs_root = run_dir / "evidence" / "harbor_jobs"
    tasks_out_dir = run_dir / "tasks"

    for slug, task in list(state.tasks.items()):
        if task.nop_reward != 0.0 or task.oracle_reward != 1.0:
            typer.echo(f"[jury] Skipping {slug} (did not pass nop/oracle).")
            continue
        if not force and task.jury_solve_rate is not None:
            typer.echo(f"[jury] {slug} already measured ({task.jury_solved_count}/{task.jury_attempts}).")
            continue

        typer.echo(f"[jury] Measuring difficulty of {slug} with {llm.settings.juror_model} (k={k})...")
        updated = jury_and_deepen_task(
            task=task,
            slot=slot_by_id[task.slot_id],
            llm=llm,
            repo_path=repo_path,
            tasks_out_dir=tasks_out_dir,
            jobs_root=jobs_root,
            coverage_data=cov_data,
            baseline_p2p_ids=state.pass_to_pass_ids,
            click_vocab=click_vocab,
            k=k,
            max_rounds=max_rounds,
            solve_threshold=threshold,
        )
        state.tasks[slug] = updated
        _save_state(run_dir, state)
        typer.echo(
            f"[jury] {slug}: solve_rate={updated.jury_solved_count}/{updated.jury_attempts} "
            f"(rounds={updated.jury_rounds}, deepen_attempts={updated.deepen_attempts}, traps={len(updated.regression_traps)})"
        )

    _merge_llm_usage(state, llm)
    _save_state(run_dir, state)


@app.command()
def mutate(
    repo_path: Path = typer.Option(Path("repos/click"), help="Clean pallets/click@8.5.1 git checkout."),
    run_dir: Path = typer.Option(Path("runs/click_8_5_1"), help="Factory output workspace."),
    cache_dir: Path = typer.Option(Path(".cache"), help="Cache directory."),
    env_file: Optional[Path] = typer.Option(Path(".env"), help="Optional .env file with LLM keys."),
    min_kill_rate: float = typer.Option(0.80, help="Minimum required AST mutant kill rate."),
    force: bool = typer.Option(False, help="Re-run mutation testing even if already MUTATION_PASSED."),
) -> None:
    """Run diff-scoped AST mutation testing in Linux Docker + counter-example test strengthening."""
    state = _load_state(run_dir)
    llm = _make_llm(env_file, cache_dir / "llm")
    jobs_root = run_dir / "evidence" / "harbor_jobs"
    tasks_out_dir = run_dir / "tasks"

    for slug, task in list(state.tasks.items()):
        if task.oracle_reward != 1.0 or task.nop_reward != 0.0:
            typer.echo(f"[mutate] Skipping {slug} (did not pass nop/oracle).")
            continue
        if not force and (task.mutation_kill_rate or 0.0) >= min_kill_rate and task.mutations:
            typer.echo(f"[mutate] {slug} already passed mutation gate ({task.mutation_kill_rate:.0%}).")
            continue

        typer.echo(f"[mutate] Generating and evaluating diff-scoped AST mutants for {slug}...")
        t0 = time.monotonic()
        snap = llm.snapshot_usage()
        updated = run_mutation_gate_and_strengthen(
            task=task,
            llm=llm,
            repo_path=repo_path,
            tasks_out_dir=tasks_out_dir,
            jobs_root=jobs_root,
            pass_to_pass_ids=task.pass_to_pass_ids or state.pass_to_pass_ids,
            min_kill_rate=min_kill_rate,
        )
        _apply_task_delta(updated, llm, snap, extra_wall=time.monotonic() - t0)
        state.tasks[slug] = updated
        _save_state(run_dir, state)
        typer.echo(
            f"[mutate] {slug}: kill_rate={(updated.mutation_kill_rate or 0.0):.0%} "
            f"({sum(1 for m in updated.mutations if m.killed)}/{len(updated.mutations)}), "
            f"strengthen_attempts={updated.strengthen_attempts}"
        )

    _merge_llm_usage(state, llm)
    _save_state(run_dir, state)


@app.command()
def matrix(
    run_dir: Path = typer.Option(Path("runs/click_8_5_1"), help="Factory output workspace."),
) -> None:
    """Compute the NxN cross-task orthogonality matrix in Docker."""
    state = _load_state(run_dir)
    ready = [t for t in state.tasks.values() if t.oracle_reward == 1.0]
    if not ready:
        raise typer.BadParameter("No oracle-passing tasks found for orthogonality matrix.")
    typer.echo(f"[matrix] Running {len(ready)}x{len(ready)} cross-task orthogonality matrix in Docker...")
    mat = run_orthogonality_matrix(ready)
    state.orthogonality_matrix = mat
    for t in ready:
        if t.harbor_lint_ok and t.nop_reward == 0.0 and t.oracle_reward == 1.0:
            t.status = TaskStatus.COMPLETED
    _save_state(run_dir, state)
    typer.echo("[matrix] Completed orthogonality matrix.")


@app.command()
def diversity(
    repo_path: Path = typer.Option(Path("repos/click"), help="Clean pallets/click@8.5.1 git checkout."),
    run_dir: Path = typer.Option(Path("runs/click_8_5_1"), help="Factory output workspace."),
    threshold: float = typer.Option(0.5, help="Near-duplicate similarity threshold."),
) -> None:
    """Measure pairwise Jaccard variation across generated packages and emit evidence/diversity.md."""
    state = _load_state(run_dir)
    tasks = list(state.tasks.values())
    if not tasks:
        raise typer.BadParameter(f"No tasks found in {run_dir}.")
    res = measure_diversity(tasks, repo_path, threshold=threshold)
    state.diversity_max_similarity = res["max_similarity"]
    state.diversity_mean_similarity = res["mean_similarity"]
    state.diversity_pairs = res["pairs"]
    div_path = write_diversity_report(res, run_dir / "evidence" / "diversity.md")
    _save_state(run_dir, state)
    typer.echo(
        f"[diversity] Wrote {div_path} | max={res['max_similarity']:.4f}, "
        f"mean={res['mean_similarity']:.4f}, near_dups={len(res['near_duplicates'])}"
    )


@app.command()
def recheck(
    repo_path: Path = typer.Option(Path("repos/click"), help="Clean pallets/click@8.5.1 git checkout."),
    run_dir: Path = typer.Option(Path("runs/click_8_5_1"), help="Factory output workspace."),
) -> None:
    """Re-verify all emitted Harbor packages locally (structure, lint, hygiene, grounding, fairness, feature-absent, diversity) with zero LLM calls."""
    state = _load_state(run_dir)
    if not state.tasks:
        raise typer.BadParameter(f"No tasks found in {run_dir}.")
    click_vocab = build_click_vocab(repo_path)
    all_ok = True

    for slug, task in state.tasks.items():
        tdir = Path(task.task_dir)
        req_files = [
            tdir / "instruction.md",
            tdir / "task.toml",
            tdir / "environment" / "Dockerfile",
            tdir / "solution" / "solve.sh",
            tdir / "solution" / "reference.diff",
            tdir / "tests" / "test.sh",
            tdir / "tests" / "reward.py",
            tdir / "tests" / "fail_to_pass.json",
            tdir / "tests" / "pass_to_pass.json",
            tdir / "tests" / "feature" / task.test_filename,
        ]
        struct_ok = all(p.is_file() for p in req_files)
        lint_ok, lint_out = run_harbor_lint(tdir)
        hyg_ok, hyg_issues = hygiene_gate(task.instruction_md, task.reference_diff)
        gnd_ok, _ = grounding_gate(task.reference_diff)
        fair_ok, unstated = fairness_gate(task.instruction_md, task.test_code, click_vocab)
        abs_ok, abs_failed, abs_total, _ = feature_absent_gate(
            repo_path, task.test_code, task.test_filename, min_tests=6
        )
        ok = struct_ok and lint_ok and hyg_ok and gnd_ok and fair_ok and abs_ok
        if not ok:
            all_ok = False
        typer.echo(
            f"[recheck] {slug}: struct={struct_ok}, lint={lint_ok}, hygiene={hyg_ok}, "
            f"ground={gnd_ok}, fair={fair_ok}{'' if fair_ok else f'({unstated[:4]})'}, "
            f"absent={abs_failed}/{abs_total}"
        )

    div_res = measure_diversity(list(state.tasks.values()), repo_path)
    typer.echo(
        f"[recheck] diversity: max={div_res['max_similarity']:.4f}, "
        f"mean={div_res['mean_similarity']:.4f}, near_dups={len(div_res['near_duplicates'])}"
    )
    if not all_ok or div_res["near_duplicates"]:
        raise typer.Exit(code=1)


@app.command()
def usage(
    run_dir: Path = typer.Option(Path("runs/click_8_5_1"), help="Factory output workspace."),
) -> None:
    """Print per-task and aggregate token, cost, wall-time, and first-pass yield telemetry."""
    state = _load_state(run_dir)
    u = state.llm_usage
    typer.echo(
        f"Models: generator={state.generator_model or 'N/A'} | juror={state.juror_model or 'N/A'}"
    )
    typer.echo(
        f"Total calls: {u.api_calls} live, {u.cache_hits} cached | "
        f"Tokens: {u.prompt_tokens:,} prompt + {u.completion_tokens:,} completion "
        f"= {u.prompt_tokens + u.completion_tokens:,}"
    )
    typer.echo(
        f"Cost: ${u.est_cost_usd:.4f} actual (equiv ${u.equiv_cost_usd:.4f}) | "
        f"LLM wall={u.wall_time_sec:.1f}s | first_pass_yield={state.first_pass_yield:.0%}"
    )
    for slug, t in state.tasks.items():
        typer.echo(
            f"  - {slug}: {t.api_calls} live / {t.cache_hits} cached | "
            f"{t.prompt_tokens + t.completion_tokens:,} tok | "
            f"${t.est_cost_usd:.2f} (eq ${t.equiv_cost_usd:.4f}) | {t.wall_time_sec:.1f}s | "
            f"1st_pass={t.first_pass} | jury={t.jury_solved_count}/{t.jury_attempts}"
        )


@app.command()
def report(
    repo_path: Path = typer.Option(Path("repos/click"), help="Clean pallets/click@8.5.1 git checkout."),
    run_dir: Path = typer.Option(Path("runs/click_8_5_1"), help="Factory output workspace."),
) -> None:
    """Write evidence/summary.json, evidence/pipeline_run.json, evidence/diversity.md, and evidence/report.html."""
    state = _load_state(run_dir)
    if state.tasks and state.diversity_max_similarity is None and repo_path.exists():
        res = measure_diversity(list(state.tasks.values()), repo_path)
        state.diversity_max_similarity = res["max_similarity"]
        state.diversity_mean_similarity = res["mean_similarity"]
        state.diversity_pairs = res["pairs"]
        write_diversity_report(res, run_dir / "evidence" / "diversity.md")
    summary_path, html_path = write_evidence_reports(state, run_dir / "evidence")
    _save_state(run_dir, state)
    typer.echo(f"[report] Wrote {summary_path}, pipeline_run.json, and {html_path}")


@app.command("run-all")
def run_all(
    repo_path: Path = typer.Option(Path("repos/click"), help="Clean pallets/click@8.5.1 git checkout."),
    run_dir: Path = typer.Option(Path("runs/click_8_5_1"), help="Factory output workspace."),
    cache_dir: Path = typer.Option(Path(".cache"), help="Cache directory."),
    env_file: Optional[Path] = typer.Option(Path(".env"), help="Optional .env file with LLM keys."),
    seed: int = typer.Option(1, help="Seed for 2-axis variation planner."),
    limit: int = typer.Option(5, min=1, max=5, help="Number of tasks to synthesize & validate."),
    force: bool = typer.Option(False, help="Force regeneration/re-validation of existing tasks."),
) -> None:
    """Run the full resumable Track 1 pipeline end-to-end: prepare->generate->validate->jury->mutate->matrix->diversity->report."""
    prepare(repo_path=repo_path, run_dir=run_dir, cache_dir=cache_dir, seed=seed, force_cov=False)
    generate(
        repo_path=repo_path,
        run_dir=run_dir,
        cache_dir=cache_dir,
        env_file=env_file,
        seed=seed,
        limit=limit,
        force=force,
        reset=force,
    )
    validate(repo_path=repo_path, run_dir=run_dir, cache_dir=cache_dir, env_file=env_file, force=force)
    jury(repo_path=repo_path, run_dir=run_dir, cache_dir=cache_dir, env_file=env_file, force=force)
    mutate(
        repo_path=repo_path,
        run_dir=run_dir,
        cache_dir=cache_dir,
        env_file=env_file,
        min_kill_rate=0.80,
        force=force,
    )
    matrix(run_dir=run_dir)
    diversity(repo_path=repo_path, run_dir=run_dir)
    report(repo_path=repo_path, run_dir=run_dir)


if __name__ == "__main__":
    app()
