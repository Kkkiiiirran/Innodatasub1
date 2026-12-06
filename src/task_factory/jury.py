"""Solver-in-the-loop jury difficulty gate and adversarial task deepening loop."""

from __future__ import annotations

import json
import subprocess
import tempfile
import time
from pathlib import Path

from pydantic import BaseModel, Field

from task_factory.config import (
    DEFAULT_BASE_COMMIT,
    DEFAULT_LICENSE,
    DEFAULT_REPO_URL,
    AnchoredEdit,
    CandidateTask,
    JuryRoundRecord,
    SlotSpec,
    TaskStatus,
)
from task_factory.coverage import select_regression_slice
from task_factory.edits import EditApplicationError, build_verified_git_diff
from task_factory.gates import (
    build_click_vocab,
    fairness_gate,
    feature_absent_gate,
    grounding_gate,
    hygiene_gate,
)
from task_factory.llm import CachedLLMClient
from task_factory.mutator import ensure_base_docker_image
from task_factory.packager import _REWARD_PY, package_task
from task_factory.synthesizer import (
    _extract_class_snippets,
    audit_blind_reader,
    deepen_task,
    repair_for_fairness,
    repair_tests_on_nop_leak,
)
from task_factory.validator import validate_and_repair_task


class _JurorEditsPayload(BaseModel):
    edits: list[AnchoredEdit] = Field(default_factory=list)


_DEEPEN_MECHANISMS = [
    "Cross-feature precedence, parameter-source priority (CLI vs envvar vs default_map vs prompt), and multi-rule interaction traps",
    "Lifecycle call ordering, nested/re-entrant context state, and strict exception priority boundaries",
]


def parse_jury_grades(raw_results: list[dict], k: int) -> dict:
    """Summarize per-attempt Docker jury grades into solve rate, failed F2P tests, and regression traps."""
    rewards: list[float] = []
    solved_count = 0
    failed_counts: dict[str, int] = {}
    trap_set: list[str] = []
    seen_traps: set[str] = set()

    for idx in range(k):
        rec = next((r for r in raw_results if r.get("attempt") == idx), None)
        if not rec:
            rewards.append(0.0)
            continue
        rw = float(rec.get("reward", 0.0) or 0.0)
        rewards.append(rw)
        if rw == 1.0 and not rec.get("traps"):
            solved_count += 1
        for f in rec.get("f2p_failed") or []:
            nid = f.split(" (", 1)[0]
            failed_counts[nid] = failed_counts.get(nid, 0) + 1
        for trap in rec.get("traps") or []:
            if trap not in seen_traps:
                seen_traps.add(trap)
                trap_set.append(trap)

    solve_rate = round(solved_count / k, 4) if k > 0 else 0.0
    most_failed = [nid for nid, _ in sorted(failed_counts.items(), key=lambda kv: (-kv[1], kv[0]))]
    return {
        "k": k,
        "solved_count": solved_count,
        "solve_rate": solve_rate,
        "rewards": rewards,
        "failed_tests": most_failed,
        "regression_traps": trap_set[:15],
    }


def _filter_gold_green_traps(
    repo_path: Path,
    reference_diff: str,
    candidate_traps: list[str],
    image_tag: str = "click-task-factory-base:8.5.1",
) -> list[str]:
    """Confirm candidate regression traps genuinely pass with the reference (gold) patch."""
    if not candidate_traps:
        return []
    with tempfile.TemporaryDirectory(prefix="tf_traps_") as tmp:
        work = Path(tmp)
        (work / "reference.diff").write_text(reference_diff, encoding="utf-8", newline="\n")
        (work / "traps.json").write_text(json.dumps(candidate_traps), encoding="utf-8", newline="\n")
        script = '''
import json, subprocess, pathlib, sys
subprocess.run(["git", "config", "--global", "--add", "safe.directory", "/app"], check=True)
work = pathlib.Path("/work")
traps = json.loads((work / "traps.json").read_text())
subprocess.run(["git", "-C", "/app", "apply", "--whitespace=nowarn", "/work/reference.diff"], check=True)
seen = set()
targets = []
for nid in traps:
    base = nid.split("[", 1)[0]
    if base not in seen:
        seen.add(base)
        targets.append(base)
pt = subprocess.run(
    [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-rA", "--tb=no", *targets],
    cwd="/app",
    capture_output=True,
    text=True,
)
passed = set()
for line in (pt.stdout + "\\n" + pt.stderr).splitlines():
    if line.startswith("PASSED ") and "::" in line:
        passed.add(line[len("PASSED "):].strip())
green = [t for t in traps if t in passed]
(work / "green.json").write_text(json.dumps(green))
'''
        (work / "check_traps.py").write_text(script, encoding="utf-8", newline="\n")
        proc = subprocess.run(
            ["docker", "run", "--rm", "-v", f"{work.resolve()}:/work", image_tag, "python", "/work/check_traps.py"],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if proc.returncode != 0 or not (work / "green.json").is_file():
            return []
        return json.loads((work / "green.json").read_text(encoding="utf-8"))


def run_solver_jury(
    task: CandidateTask,
    slot: SlotSpec,
    llm: CachedLLMClient,
    repo_path: Path,
    round_idx: int = 0,
    k: int = 3,
    baseline_p2p_ids: list[str] | None = None,
    image_tag: str = "click-task-factory-base:8.5.1",
) -> dict:
    """Have the weak juror model attempt the task k times one-shot from instruction.md only, then grade in Docker."""
    target_files = task.contract.target_files if task.contract else slot.target_files
    source_context = _extract_class_snippets(
        repo_path,
        target_files,
        slot.target_classes,
        max_class_lines=100,
        max_total_chars=7000,
        focus_hint=task.instruction_md[:2000],
    )

    system_prompt = (
        "You are an AI coding agent solving a feature-addition task on `pallets/click` 8.5.1 in ONE shot. "
        "Read `instruction.md` carefully and implement every rule, edge case, precedence order, and error behavior "
        "cleanly as anchored edits against the provided Click 8.5.1 source snippets. "
        "CRITICAL RULES:\n"
        "- Every `anchor` MUST match verbatim from the provided source and be unique (>=3 lines).\n"
        "- NEVER add duplicate methods; use `replace_block` on existing methods.\n"
        "- Put any new stdlib imports (e.g. `json`, `re`, `datetime`) inside method bodies to respect `test_light_imports`.\n"
        "Return ONLY valid JSON matching {\"edits\": [...]}."
    )
    user_prompt = f"""
Feature Specification (`instruction.md`):
{task.instruction_md[:3800]}

Click 8.5.1 Source Snippets:
{source_context}

Return JSON:
{{
  "edits": [
    {{
      "file_path": "src/click/...",
      "action": "replace_block" | "insert_after" | "insert_before",
      "anchor": "exact verbatim code snippet",
      "new_code": "exact Python code"
    }}
  ]
}}
"""
    temps = [0.1, 0.4, 0.7]
    valid_diffs: list[tuple[int, str]] = []
    raw_results: list[dict] = []
    first_passing_diff = ""

    for attempt_idx in range(k):
        temp = temps[attempt_idx % len(temps)]
        try:
            payload = llm.complete_model(
                schema=_JurorEditsPayload,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                tag=f"jury_{task.slug}_r{round_idx}_k{attempt_idx}",
                role="juror",
                temperature=temp,
                max_tokens=2800,
            )
            diff_text = build_verified_git_diff(repo_path, payload.edits)
            valid_diffs.append((attempt_idx, diff_text))
        except Exception as exc:
            raw_results.append(
                {
                    "attempt": attempt_idx,
                    "reward": 0.0,
                    "status": f"edit_error: {str(exc)[:180]}",
                    "f2p_failed": list(task.fail_to_pass),
                    "traps": [],
                }
            )

    if valid_diffs:
        task_dir = Path(task.task_dir)
        ensure_base_docker_image(task_dir / "environment", image_tag=image_tag)
        p2p_slice = list(task.pass_to_pass_ids)
        full_p2p = list(baseline_p2p_ids or [])

        with tempfile.TemporaryDirectory(prefix="tf_jury_") as tmp:
            work = Path(tmp)
            (work / "reward.py").write_text(_REWARD_PY, encoding="utf-8", newline="\n")
            (work / "feature_test.py").write_text(task.test_code, encoding="utf-8", newline="\n")
            (work / "f2p.json").write_text(json.dumps(task.fail_to_pass), encoding="utf-8", newline="\n")
            (work / "p2p.json").write_text(json.dumps(p2p_slice), encoding="utf-8", newline="\n")
            (work / "full_p2p.json").write_text(json.dumps(full_p2p), encoding="utf-8", newline="\n")

            manifest = []
            for idx_a, diff_txt in valid_diffs:
                dname = f"juror_{idx_a}.diff"
                (work / dname).write_text(diff_txt, encoding="utf-8", newline="\n")
                manifest.append({"attempt": idx_a, "diff_file": dname})
            (work / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8", newline="\n")

            runner_script = f'''
import json, subprocess, pathlib, shutil, sys
subprocess.run(["git", "config", "--global", "--add", "safe.directory", "/app"], check=True)
work = pathlib.Path("/work")
manifest = json.loads((work / "manifest.json").read_text())
p2p = json.loads((work / "p2p.json").read_text())
full_p2p = json.loads((work / "full_p2p.json").read_text())
full_p2p_set = set(full_p2p)
p2p_set = set(p2p)
results = []

seen = set()
targets = ["tests/{task.test_filename}"]
for nid in p2p:
    base = nid.split("[", 1)[0]
    if base not in seen:
        seen.add(base)
        targets.append(base)
if not p2p or len(p2p) > 250:
    targets = ["tests"]

for item in manifest:
    att = item["attempt"]
    subprocess.run(["git", "-C", "/app", "checkout", "--", "."], check=True)
    subprocess.run(["git", "-C", "/app", "clean", "-fdx", "--", "src", "tests"], check=True)
    ap = subprocess.run(["git", "-C", "/app", "apply", "--whitespace=nowarn", f"/work/{{item['diff_file']}}"], capture_output=True, text=True)
    if ap.returncode != 0:
        results.append({{"attempt": att, "reward": 0.0, "status": "git_apply_failed", "f2p_failed": [], "traps": []}})
        continue
    shutil.copy2("/work/feature_test.py", "/app/tests/{task.test_filename}")
    pt = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-rA", "--tb=no", "--continue-on-collection-errors", *targets],
        cwd="/app",
        capture_output=True,
        text=True,
    )
    out_txt = work / f"pytest_{{att}}.txt"
    out_txt.write_text(pt.stdout + "\\n" + pt.stderr)
    out_dir = work / f"out_{{att}}"
    out_dir.mkdir(exist_ok=True)
    subprocess.run(
        [sys.executable, "/work/reward.py", str(out_txt), "/work/f2p.json", "/work/p2p.json", str(out_dir), str(pt.returncode)],
        check=True,
    )
    rw = float((out_dir / "reward.txt").read_text().strip())
    details = json.loads((out_dir / "details.json").read_text())

    # If juror passed the slice and scored >0, check full Click suite for hidden regression traps
    traps = []
    if rw > 0.0 and not details.get("p2p_failed") and full_p2p:
        pt_full = subprocess.run(
            [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-rA", "--tb=no", "tests"],
            cwd="/app",
            capture_output=True,
            text=True,
        )
        if pt_full.returncode != 0:
            for line in (pt_full.stdout + "\\n" + pt_full.stderr).splitlines():
                if (line.startswith("FAILED ") or line.startswith("ERROR ")) and "::" in line:
                    rest = line.split(" ", 1)[1].strip()
                    nid = rest.split(" - ", 1)[0].strip()
                    if nid in full_p2p_set and nid not in p2p_set:
                        traps.append(nid)

    results.append({{
        "attempt": att,
        "reward": rw,
        "status": "ok",
        "f2p_failed": details.get("f2p_failed") or [],
        "traps": traps[:15],
    }})

(work / "results.json").write_text(json.dumps(results))
'''
            (work / "run_jury.py").write_text(runner_script, encoding="utf-8", newline="\n")
            proc = subprocess.run(
                [
                    "docker",
                    "run",
                    "--rm",
                    "-v",
                    f"{work.resolve()}:/work",
                    image_tag,
                    "python",
                    "/work/run_jury.py",
                ],
                capture_output=True,
                text=True,
                timeout=420,
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    f"Docker jury runner failed (rc={proc.returncode}):\n{proc.stdout}\n{proc.stderr}"
                )
            docker_results = json.loads((work / "results.json").read_text(encoding="utf-8"))
            raw_results.extend(docker_results)
            diff_by_idx = dict(valid_diffs)
            for r in docker_results:
                if r.get("reward", 0.0) == 1.0 and not first_passing_diff:
                    first_passing_diff = diff_by_idx.get(r["attempt"], "")

    summary = parse_jury_grades(raw_results, k=k)
    if summary["regression_traps"]:
        summary["regression_traps"] = _filter_gold_green_traps(
            repo_path, task.reference_diff, summary["regression_traps"], image_tag=image_tag
        )
    if not first_passing_diff and valid_diffs:
        first_passing_diff = valid_diffs[0][1]
    summary["sample_patch_excerpt"] = first_passing_diff
    return summary


def _accumulate_telemetry(dst: CandidateTask, delta: dict, extra_wall: float = 0.0) -> None:
    dst.api_calls += int(delta.get("api_calls", 0))
    dst.cache_hits += int(delta.get("cache_hits", 0))
    dst.prompt_tokens += int(delta.get("prompt_tokens", 0))
    dst.completion_tokens += int(delta.get("completion_tokens", 0))
    dst.est_cost_usd = round(dst.est_cost_usd + float(delta.get("est_cost_usd", 0.0)), 6)
    dst.equiv_cost_usd = round(dst.equiv_cost_usd + float(delta.get("equiv_cost_usd", 0.0)), 6)
    dst.wall_time_sec = round(dst.wall_time_sec + float(delta.get("wall_time_sec", 0.0)) + extra_wall, 3)


def jury_and_deepen_task(
    task: CandidateTask,
    slot: SlotSpec,
    llm: CachedLLMClient,
    repo_path: Path,
    tasks_out_dir: Path,
    jobs_root: Path,
    coverage_data: dict,
    baseline_p2p_ids: list[str],
    click_vocab: set[str] | None = None,
    k: int = 3,
    max_rounds: int = 2,
    solve_threshold: float = 0.34,
    repo_url: str = DEFAULT_REPO_URL,
    base_commit: str = DEFAULT_BASE_COMMIT,
    license_name: str = DEFAULT_LICENSE,
) -> CandidateTask:
    """Measure weak-juror solve rate; if > solve_threshold, deepen & re-validate up to max_rounds."""
    if task.nop_reward != 0.0 or task.oracle_reward != 1.0:
        raise RuntimeError(f"Task {task.slug} must pass nop=0.0 and oracle=1.0 before jury.")

    vocab = click_vocab or build_click_vocab(repo_path)
    best_task = task.model_copy(deep=True)
    best_task.jury_history = []

    t0 = time.monotonic()
    snap = llm.snapshot_usage()
    r0 = run_solver_jury(
        task=best_task,
        slot=slot,
        llm=llm,
        repo_path=repo_path,
        round_idx=0,
        k=k,
        baseline_p2p_ids=baseline_p2p_ids,
    )
    _accumulate_telemetry(best_task, llm.delta_usage(snap), extra_wall=time.monotonic() - t0)

    best_task.jury_solve_rate = r0["solve_rate"]
    best_task.jury_solved_count = r0["solved_count"]
    best_task.jury_attempts = r0["k"]
    best_task.jury_rounds = 0
    best_task.jury_failed_tests = r0["failed_tests"]
    best_task.jury_attempt_rewards = r0["rewards"]
    if r0["regression_traps"]:
        merged_traps = list(dict.fromkeys([*best_task.regression_traps, *r0["regression_traps"]]))
        best_task.regression_traps = merged_traps[:15]
        best_task.pass_to_pass_ids = list(dict.fromkeys([*best_task.pass_to_pass_ids, *best_task.regression_traps]))[:95]

    best_task.jury_history.append(
        JuryRoundRecord(
            round_idx=0,
            k=r0["k"],
            solved_count=r0["solved_count"],
            solve_rate=r0["solve_rate"],
            rewards=r0["rewards"],
            failed_tests=r0["failed_tests"],
            regression_traps=r0["regression_traps"],
            deepen_mechanism="initial",
            deepen_kept=True,
        )
    )

    last_sample_patch = r0.get("sample_patch_excerpt", "")
    last_failed_tests = r0["failed_tests"]
    last_solved = r0["solved_count"]

    if best_task.jury_solve_rate > solve_threshold:
        for round_idx in range(1, max_rounds + 1):
            mech = _DEEPEN_MECHANISMS[(round_idx - 1) % len(_DEEPEN_MECHANISMS)]
            best_task.deepen_attempts += 1
            rt0 = time.monotonic()
            rsnap = llm.snapshot_usage()
            kept = False
            rec_solve_rate = best_task.jury_solve_rate
            rec_solved = best_task.jury_solved_count
            rec_rewards: list[float] = []
            rec_failed: list[str] = []
            rec_traps: list[str] = []

            try:
                assert best_task.contract is not None
                (
                    new_contract,
                    new_instr,
                    new_test_code,
                    new_f2p,
                    new_edits,
                    new_diff,
                ) = deepen_task(
                    llm=llm,
                    repo_path=repo_path,
                    slot=slot,
                    contract=best_task.contract,
                    instruction_md=best_task.instruction_md,
                    test_filename=best_task.test_filename,
                    test_code=best_task.test_code,
                    juror_solved_count=last_solved,
                    juror_k=k,
                    juror_failed_tests=last_failed_tests,
                    juror_patch_excerpt=last_sample_patch,
                    mechanism=mech,
                    round_idx=round_idx,
                )

                # Local pre-Docker gates on deepened candidate
                hyg_ok, _ = hygiene_gate(new_instr, new_diff)
                gnd_ok, _ = grounding_gate(new_diff)
                fair_ok, unstated = fairness_gate(new_instr, new_test_code, vocab)
                if not fair_ok:
                    new_instr, new_test_code, new_f2p = repair_for_fairness(
                        llm=llm,
                        contract=new_contract,
                        instruction_md=new_instr,
                        test_filename=best_task.test_filename,
                        test_code=new_test_code,
                        unstated_words=unstated,
                        attempt=round_idx,
                    )
                    fair_ok, unstated = fairness_gate(new_instr, new_test_code, vocab)

                abs_ok, abs_failed, abs_total, passing_nids = feature_absent_gate(
                    repo_path, new_test_code, best_task.test_filename, min_tests=6
                )
                if passing_nids:
                    new_test_code, new_f2p = repair_tests_on_nop_leak(
                        llm=llm,
                        contract=new_contract,
                        instruction_md=new_instr,
                        test_filename=best_task.test_filename,
                        current_test_code=new_test_code,
                        baseline_passing_node_ids=passing_nids,
                        attempt=round_idx,
                    )
                    abs_ok, abs_failed, abs_total, _ = feature_absent_gate(
                        repo_path, new_test_code, best_task.test_filename, min_tests=6
                    )

                audit_ok, audit_notes, audited_instr = audit_blind_reader(
                    llm, new_instr, new_test_code, f"{new_contract.slug}_r{round_idx}"
                )

                new_slice = (
                    select_regression_slice(
                        coverage_data=coverage_data,
                        repo_path=repo_path,
                        reference_diff=new_diff,
                        cap=80,
                        extra_traps=best_task.regression_traps,
                    )
                    if coverage_data
                    else list(best_task.pass_to_pass_ids)
                )

                cand = CandidateTask(
                    slug=best_task.slug,
                    slot_id=best_task.slot_id,
                    archetype=best_task.archetype,
                    behavior_shape=best_task.behavior_shape,
                    status=TaskStatus.EDITS_VERIFIED,
                    contract=new_contract,
                    instruction_md=audited_instr,
                    test_filename=best_task.test_filename,
                    test_code=new_test_code,
                    fail_to_pass=new_f2p,
                    pass_to_pass_ids=new_slice,
                    pass_to_pass_count=len(new_slice),
                    regression_traps=list(best_task.regression_traps),
                    edits=new_edits,
                    reference_diff=new_diff,
                    hygiene_ok=hyg_ok,
                    grounding_ok=gnd_ok,
                    fairness_ok=fair_ok,
                    fairness_unstated=unstated,
                    feature_absent_ok=abs_ok,
                    feature_absent_failed=abs_failed,
                    blind_audit_passed=audit_ok,
                    blind_audit_notes=audit_notes,
                )

                cand = validate_and_repair_task(
                    task=cand,
                    slot=slot,
                    llm=llm,
                    repo_path=repo_path,
                    tasks_out_dir=tasks_out_dir,
                    jobs_root=jobs_root / f"deepen_r{round_idx}",
                    pass_to_pass_ids=new_slice or baseline_p2p_ids,
                    repo_url=repo_url,
                    base_commit=base_commit,
                    license_name=license_name,
                )

                if cand.status == TaskStatus.HARBOR_PASSED:
                    rj = run_solver_jury(
                        task=cand,
                        slot=slot,
                        llm=llm,
                        repo_path=repo_path,
                        round_idx=round_idx,
                        k=k,
                        baseline_p2p_ids=baseline_p2p_ids,
                    )
                    rec_solve_rate = rj["solve_rate"]
                    rec_solved = rj["solved_count"]
                    rec_rewards = rj["rewards"]
                    rec_failed = rj["failed_tests"]
                    rec_traps = rj["regression_traps"]
                    if rec_traps:
                        cand.regression_traps = list(dict.fromkeys([*cand.regression_traps, *rec_traps]))[:15]
                        cand.pass_to_pass_ids = list(dict.fromkeys([*cand.pass_to_pass_ids, *cand.regression_traps]))[:95]

                    # Keep deepened candidate only if strictly harder, or equal difficulty with richer F2P surface
                    is_better = (rec_solve_rate < (best_task.jury_solve_rate or 1.0)) or (
                        rec_solve_rate == (best_task.jury_solve_rate or 1.0)
                        and len(cand.fail_to_pass) > len(best_task.fail_to_pass)
                    )
                    if is_better:
                        kept = True
                        # Preserve cumulative counters from best_task
                        cand.deepen_attempts = best_task.deepen_attempts
                        cand.repair_attempts = best_task.repair_attempts + cand.repair_attempts
                        cand.api_calls = best_task.api_calls
                        cand.cache_hits = best_task.cache_hits
                        cand.prompt_tokens = best_task.prompt_tokens
                        cand.completion_tokens = best_task.completion_tokens
                        cand.est_cost_usd = best_task.est_cost_usd
                        cand.equiv_cost_usd = best_task.equiv_cost_usd
                        cand.wall_time_sec = best_task.wall_time_sec
                        cand.jury_history = list(best_task.jury_history)
                        cand.jury_solve_rate = rec_solve_rate
                        cand.jury_solved_count = rec_solved
                        cand.jury_attempts = rj["k"]
                        cand.jury_rounds = round_idx
                        cand.jury_failed_tests = rec_failed
                        cand.jury_attempt_rewards = rec_rewards
                        best_task = cand
                        last_sample_patch = rj.get("sample_patch_excerpt", last_sample_patch)
                        last_failed_tests = rec_failed
                        last_solved = rec_solved
            except Exception as exc:
                best_task.errors.append(f"Deepen round {round_idx} skipped ({type(exc).__name__}): {str(exc)[:180]}")

            _accumulate_telemetry(best_task, llm.delta_usage(rsnap), extra_wall=time.monotonic() - rt0)
            best_task.jury_history.append(
                JuryRoundRecord(
                    round_idx=round_idx,
                    k=k,
                    solved_count=rec_solved,
                    solve_rate=rec_solve_rate,
                    rewards=rec_rewards,
                    failed_tests=rec_failed,
                    regression_traps=rec_traps,
                    deepen_mechanism=mech,
                    deepen_kept=kept,
                )
            )
            if (best_task.jury_solve_rate or 1.0) <= solve_threshold:
                break

    # Ensure on-disk task package matches best_task (especially if a deepen candidate was discarded)
    package_task(
        best_task,
        tasks_out_dir,
        pass_to_pass_ids=best_task.pass_to_pass_ids or baseline_p2p_ids,
        repo_url=repo_url,
        base_commit=base_commit,
        license_name=license_name,
    )
    return best_task
