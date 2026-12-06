"""Harbor 0.25.x task validation, targeted repair loop, AST mutation gate, and 5x5 orthogonality matrix."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Literal

from task_factory.config import (
    DEFAULT_BASE_COMMIT,
    DEFAULT_LICENSE,
    DEFAULT_REPO_URL,
    CandidateTask,
    SlotSpec,
    TaskStatus,
)
from task_factory.llm import CachedLLMClient
from task_factory.mutator import (
    ensure_base_docker_image,
    evaluate_mutants_in_docker,
    generate_diff_scoped_mutants,
)
from task_factory.packager import package_task
from task_factory.synthesizer import (
    extract_pytest_node_ids,
    repair_solution_from_failure,
    repair_tests_from_oracle_defect,
    repair_tests_on_nop_leak,
    strengthen_tests_with_mutant,
)


def _harbor_exe() -> str:
    found = shutil.which("harbor")
    if found:
        return found
    candidate = Path(sys.executable).parent / "harbor.exe"
    if candidate.exists():
        return str(candidate)
    # Windows user scripts fallback
    user_scripts = Path.home() / "AppData" / "Roaming" / "Python" / f"Python{sys.version_info.major}{sys.version_info.minor}" / "Scripts" / "harbor.exe"
    if user_scripts.exists():
        return str(user_scripts)
    raise RuntimeError("`harbor` executable not found on PATH.")


def _subprocess_env() -> dict[str, str]:
    env = dict(os.environ)
    scripts_dir = str(Path(_harbor_exe()).parent)
    if scripts_dir not in env.get("PATH", ""):
        env["PATH"] = f"{scripts_dir}{os.pathsep}{env.get('PATH', '')}"
    return env


def run_harbor_lint(task_dir: Path) -> tuple[bool, str]:
    """Run `harbor lint --json <task_dir>` and return (ok, readable_output)."""
    proc = subprocess.run(
        [_harbor_exe(), "lint", "--json", str(task_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=_subprocess_env(),
    )
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    combined = "\n".join(part for part in (out, err) if part)
    ok = proc.returncode == 0
    if out.startswith("["):
        try:
            findings = json.loads(out)
            if isinstance(findings, list) and len(findings) == 0 and proc.returncode == 0:
                return True, "0 lint findings"
        except json.JSONDecodeError:
            pass
    return ok, combined or f"rc={proc.returncode}"


def _extract_pytest_failures_excerpt(txt: str, max_chars: int = 5000) -> str:
    """Extract ERRORS, FAILURES, and short test summary sections (skipping verbose PASSES logs)."""
    lines = txt.splitlines()
    selected: list[str] = []
    capture = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("===") and stripped.endswith("==="):
            lower = stripped.lower()
            if " errors " in lower or " failures " in lower or "short test summary info" in lower:
                capture = True
                selected.append(line)
                continue
            elif capture:
                capture = False
        if capture:
            selected.append(line)

    if selected:
        joined = "\n".join(selected)
        return joined[:max_chars]
    return txt[-max_chars:]


def _extract_trial_details(job_dir: Path) -> dict:
    for dtxt in sorted(job_dir.rglob("details.json")):
        try:
            return json.loads(dtxt.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            return {}
    return {}


def _extract_trial_result(job_dir: Path) -> tuple[float | None, str]:
    """Read TrialResult JSON, reward.txt, and pytest.txt excerpt from a Harbor job directory."""
    trial_results = sorted(job_dir.rglob("result.json"))
    reward: float | None = None
    excerpt_parts: list[str] = []

    for res_path in trial_results:
        # Skip job-level result.json if trial-level exists; trial result has verifier_result
        try:
            data = json.loads(res_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if "verifier_result" not in data:
            continue
        vr = data.get("verifier_result") or {}
        rewards = vr.get("rewards") or {}
        if "reward" in rewards and rewards["reward"] is not None:
            reward = float(rewards["reward"])
        exc = data.get("exception_info")
        if exc:
            excerpt_parts.append(
                f"{exc.get('exception_type')}: {exc.get('exception_message')}"
            )
        break

    for rtxt in sorted(job_dir.rglob("reward.txt")):
        if reward is None:
            try:
                reward = float(rtxt.read_text(encoding="utf-8").strip())
            except ValueError:
                pass
        break

    for ptxt in sorted(job_dir.rglob("pytest.txt")):
        txt = ptxt.read_text(encoding="utf-8", errors="replace")
        excerpt_parts.append(_extract_pytest_failures_excerpt(txt))
        break

    for dtxt in sorted(job_dir.rglob("details.json")):
        excerpt_parts.append("details.json:\n" + dtxt.read_text(encoding="utf-8", errors="replace"))
        break

    if not excerpt_parts and job_dir.exists():
        for otxt in sorted(job_dir.rglob("oracle.txt")):
            excerpt_parts.append("oracle.txt:\n" + otxt.read_text(encoding="utf-8", errors="replace")[-2000:])
            break

    return reward, "\n\n".join(excerpt_parts)


def run_harbor_trial(
    task_dir: Path,
    agent: Literal["nop", "oracle"],
    jobs_root: Path,
    job_name: str,
    timeout_sec: int = 900,
) -> tuple[float | None, str, Path]:
    """Execute `harbor run -p <task_dir> -a <agent>` in Docker and return (reward, log_excerpt, job_dir)."""
    jobs_root.mkdir(parents=True, exist_ok=True)
    job_dir = jobs_root / job_name
    if job_dir.exists():
        shutil.rmtree(job_dir, ignore_errors=True)

    cmd = [
        _harbor_exe(),
        "run",
        "-p",
        str(task_dir),
        "-a",
        agent,
        "-k",
        "1",
        "-o",
        str(jobs_root),
        "--job-name",
        job_name,
        "-q",
        "-y",
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=_subprocess_env(),
        timeout=timeout_sec,
    )
    reward, excerpt = _extract_trial_result(job_dir)
    if not excerpt:
        excerpt = (proc.stdout or "")[-2000:] + "\n" + (proc.stderr or "")[-2000:]
    return reward, excerpt, job_dir


def _looks_like_test_invariant_defect(excerpt: str, details: dict) -> bool:
    """Detect when all 2434 Click regressions pass and the failure clearly comes only from test setup."""
    if details.get("p2p_failed") or not details.get("f2p_failed"):
        return False
    # If Click source code threw an exception or an un-caught TypeError/AttributeError occurred, repair solution first
    if "src/click/" in excerpt and "DeprecationWarning" not in excerpt:
        return False
    if "'NoneType' object is not callable" in excerpt:
        return False
    # Only skip solution repair upfront when every failure is a recognized test-author Click invariant defect
    if len(details.get("f2p_failed", [])) > 1:
        return False
    markers = (
        "DeprecationWarning",
        "--help  Show this message and exit.",
        "assert 2 == 1",
        "assert 1 == 2",
    )
    return any(m in excerpt for m in markers)


def validate_and_repair_task(
    task: CandidateTask,
    slot: SlotSpec,
    llm: CachedLLMClient,
    repo_path: Path,
    tasks_out_dir: Path,
    jobs_root: Path,
    pass_to_pass_ids: list[str],
    repo_url: str = DEFAULT_REPO_URL,
    base_commit: str = DEFAULT_BASE_COMMIT,
    license_name: str = DEFAULT_LICENSE,
    max_repairs: int = 4,
) -> CandidateTask:
    """Package, lint, run Harbor nop/oracle, and repair solution or test-invariant defects on failure."""
    task.errors = []
    task.repair_attempts = 0
    task.first_pass = False
    effective_p2p = list(task.pass_to_pass_ids) if task.pass_to_pass_ids else list(pass_to_pass_ids)
    task_dir = package_task(
        task,
        tasks_out_dir,
        pass_to_pass_ids=effective_p2p,
        repo_url=repo_url,
        base_commit=base_commit,
        license_name=license_name,
    )
    task.status = TaskStatus.PACKAGED

    lint_ok, lint_out = run_harbor_lint(task_dir)
    task.harbor_lint_ok = lint_ok
    task.harbor_lint_output = lint_out
    if not lint_ok:
        task.errors.append(f"harbor lint failed: {lint_out}")
        task.status = TaskStatus.FAILED
        return task

    nop_reward: float | None = None
    nop_excerpt = ""
    for nop_try in range(3):
        nop_reward, nop_excerpt, nop_job_dir = run_harbor_trial(
            task_dir, "nop", jobs_root, f"{task.slug}-nop"
        )
        task.nop_reward = nop_reward
        details = _extract_trial_details(nop_job_dir)
        p2p_failed_base = details.get("p2p_failed") or []
        if p2p_failed_base and nop_try < 2:
            bad_ids = {item.split(" (", 1)[0] for item in p2p_failed_base}
            filtered = [nid for nid in (task.pass_to_pass_ids or effective_p2p) if nid not in bad_ids]
            if filtered:
                task.pass_to_pass_ids = filtered
                effective_p2p = filtered
                task_dir = package_task(
                    task,
                    tasks_out_dir,
                    pass_to_pass_ids=effective_p2p,
                    repo_url=repo_url,
                    base_commit=base_commit,
                    license_name=license_name,
                )
                continue
        if nop_reward == 0.0 and not p2p_failed_base:
            break
        f2p_failed = details.get("f2p_failed") or []
        if (
            nop_reward is not None
            and 0.0 < nop_reward < 1.0
            and f2p_failed
            and nop_try < 2
        ):
            leaking = [
                nid
                for nid in task.fail_to_pass
                if not any(f == nid or f.startswith(nid + " ") for f in f2p_failed)
            ]
            if leaking:
                task.repair_attempts += 1
                try:
                    new_test_code, new_node_ids = repair_tests_on_nop_leak(
                        llm=llm,
                        contract=task.contract,  # type: ignore[arg-type]
                        instruction_md=task.instruction_md,
                        test_filename=task.test_filename,
                        current_test_code=task.test_code,
                        baseline_passing_node_ids=leaking,
                        attempt=nop_try + 1,
                    )
                    task.test_code = new_test_code
                    task.fail_to_pass = new_node_ids
                    task_dir = package_task(
                        task,
                        tasks_out_dir,
                        pass_to_pass_ids=effective_p2p,
                        repo_url=repo_url,
                        base_commit=base_commit,
                        license_name=license_name,
                    )
                    continue
                except Exception as exc:
                    task.errors.append(f"nop leak repair failed: {exc}")
                    break
        break

    if task.nop_reward != 0.0:
        task.errors.append(f"nop expected 0.0, got {task.nop_reward}: {nop_excerpt[:1200]}")
        task.status = TaskStatus.FAILED
        return task

    oracle_reward: float | None = None
    oracle_excerpt = ""
    oracle_job_dir = jobs_root
    sol_repairs = 0
    test_repairs = 0

    for step in range(max_repairs + 3):
        oracle_reward, oracle_excerpt, oracle_job_dir = run_harbor_trial(
            task_dir, "oracle", jobs_root, f"{task.slug}-oracle-try{step}"
        )
        task.oracle_reward = oracle_reward
        if oracle_reward == 1.0:
            if task.nop_reward == 0.0:
                task.errors = []
                task.first_pass = (task.repair_attempts == 0)
                task.status = TaskStatus.HARBOR_PASSED
                return task
            break

        details = _extract_trial_details(oracle_job_dir)
        p2p_failed = details.get("p2p_failed") or []

        # Decide whether to repair solution first vs isolated test invariant defect
        prefer_test_defect = (
            (sol_repairs >= max_repairs or _looks_like_test_invariant_defect(oracle_excerpt, details))
            and not p2p_failed
            and oracle_reward is not None
            and oracle_reward < 1.0
        )

        if not prefer_test_defect and sol_repairs < max_repairs:
            sol_repairs += 1
            task.repair_attempts += 1
            try:
                new_edits, new_diff = repair_solution_from_failure(
                    llm=llm,
                    repo_path=repo_path,
                    contract=task.contract,  # type: ignore[arg-type]
                    instruction_md=task.instruction_md,
                    slot=slot,
                    previous_edits=task.edits,
                    pytest_failure_excerpt=oracle_excerpt,
                    attempt=sol_repairs,
                )
                task.edits = new_edits
                task.reference_diff = new_diff
                task_dir = package_task(
                    task,
                    tasks_out_dir,
                    pass_to_pass_ids=effective_p2p,
                    repo_url=repo_url,
                    base_commit=base_commit,
                    license_name=license_name,
                )
                continue
            except Exception as exc:
                task.errors.append(f"Solution repair attempt {sol_repairs} failed: {exc}")
                continue

        if not p2p_failed and test_repairs < 3:
            test_repairs += 1
            task.repair_attempts += 1
            old_instr = task.instruction_md
            old_test_code = task.test_code
            old_f2p = list(task.fail_to_pass)
            try:
                new_instr, new_test_code, new_node_ids = repair_tests_from_oracle_defect(
                    llm=llm,
                    contract=task.contract,  # type: ignore[arg-type]
                    instruction_md=task.instruction_md,
                    test_filename=task.test_filename,
                    current_test_code=task.test_code,
                    pytest_failure_excerpt=oracle_excerpt,
                    attempt=test_repairs,
                )
                task.instruction_md = new_instr
                task.test_code = new_test_code
                task.fail_to_pass = new_node_ids
                task_dir = package_task(
                    task,
                    tasks_out_dir,
                    pass_to_pass_ids=effective_p2p,
                    repo_url=repo_url,
                    base_commit=base_commit,
                    license_name=license_name,
                )
                # Re-verify nop stays 0.0 after test repair
                nop_r, _, _ = run_harbor_trial(
                    task_dir, "nop", jobs_root, f"{task.slug}-nop-after-testfix{test_repairs}"
                )
                if nop_r != 0.0:
                    # Roll back test edit so nop does not leak
                    task.instruction_md = old_instr
                    task.test_code = old_test_code
                    task.fail_to_pass = old_f2p
                    task_dir = package_task(
                        task,
                        tasks_out_dir,
                        pass_to_pass_ids=effective_p2p,
                        repo_url=repo_url,
                        base_commit=base_commit,
                        license_name=license_name,
                    )
                    task.nop_reward = 0.0
                    task.errors.append(f"Rolled back test-defect repair {test_repairs} (nop regressed to {nop_r})")
                    break
                task.nop_reward = nop_r
                continue
            except Exception as exc:
                task.errors.append(f"Test-defect repair attempt {test_repairs} failed: {exc}")
                break
        break

    task.errors.append(f"oracle expected 1.0, got {task.oracle_reward}")
    task.status = TaskStatus.FAILED
    return task


def run_mutation_gate_and_strengthen(
    task: CandidateTask,
    llm: CachedLLMClient,
    repo_path: Path,
    tasks_out_dir: Path,
    jobs_root: Path,
    pass_to_pass_ids: list[str],
    min_kill_rate: float = 0.80,
    max_mutants: int = 6,
    max_strengthen: int = 2,
    repo_url: str = DEFAULT_REPO_URL,
    base_commit: str = DEFAULT_BASE_COMMIT,
    license_name: str = DEFAULT_LICENSE,
) -> CandidateTask:
    """Run diff-scoped AST mutation testing and strengthen tests if any mutant survives."""
    if task.oracle_reward != 1.0 or task.nop_reward != 0.0:
        raise RuntimeError(
            f"Task {task.slug} must pass nop=0.0 and oracle=1.0 before mutation testing."
        )

    task_dir = Path(task.task_dir)
    mutants = generate_diff_scoped_mutants(repo_path, task.reference_diff, max_mutants=max_mutants)
    if not mutants:
        task.mutation_kill_rate = 1.0
        task.status = TaskStatus.MUTATION_PASSED
        return task

    for strengthen_round in range(max_strengthen + 1):
        records, first_survivor = evaluate_mutants_in_docker(
            task_dir=task_dir,
            mutants=mutants,
            test_filename=task.test_filename,
        )
        task.mutations = records
        killed = sum(1 for r in records if r.killed)
        rate = round(killed / len(records), 4) if records else 1.0
        task.mutation_kill_rate = rate

        if rate >= min_kill_rate:
            task.status = TaskStatus.MUTATION_PASSED
            return task

        if first_survivor is None or strengthen_round >= max_strengthen:
            break

        # Counter-example test strengthening loop
        task.strengthen_attempts += 1
        try:
            new_test_code, new_node_ids = strengthen_tests_with_mutant(
                llm=llm,
                contract=task.contract,  # type: ignore[arg-type]
                instruction_md=task.instruction_md,
                test_filename=task.test_filename,
                current_test_code=task.test_code,
                surviving_mutant_desc=first_survivor.description,
                surviving_mutant_diff=first_survivor.unified_diff,
                attempt=strengthen_round + 1,
            )
            old_test_code = task.test_code
            old_node_ids = task.fail_to_pass

            effective_p2p = list(task.pass_to_pass_ids) if task.pass_to_pass_ids else list(pass_to_pass_ids)
            task.test_code = new_test_code
            task.fail_to_pass = new_node_ids
            task_dir = package_task(
                task,
                tasks_out_dir,
                pass_to_pass_ids=effective_p2p,
                repo_url=repo_url,
                base_commit=base_commit,
                license_name=license_name,
            )
            # Re-verify nop=0.0 and oracle=1.0 so strengthened tests do not break oracle
            nop_r, _, _ = run_harbor_trial(task_dir, "nop", jobs_root, f"{task.slug}-str{strengthen_round}-nop")
            orc_r, _, _ = run_harbor_trial(task_dir, "oracle", jobs_root, f"{task.slug}-str{strengthen_round}-oracle")
            if nop_r != 0.0 or orc_r != 1.0:
                # Roll back strengthened test if it invalidated oracle or leaked nop
                task.test_code = old_test_code
                task.fail_to_pass = old_node_ids
                task_dir = package_task(
                    task,
                    tasks_out_dir,
                    pass_to_pass_ids=effective_p2p,
                    repo_url=repo_url,
                    base_commit=base_commit,
                    license_name=license_name,
                )
                task.errors.append(
                    f"Strengthen round {strengthen_round + 1} rolled back (nop={nop_r}, oracle={orc_r})."
                )
                break
            task.nop_reward = nop_r
            task.oracle_reward = orc_r
        except Exception as exc:
            task.errors.append(f"Strengthen attempt {strengthen_round + 1} failed: {exc}")
            break

    if (task.mutation_kill_rate or 0.0) >= min_kill_rate:
        task.status = TaskStatus.MUTATION_PASSED
    else:
        task.errors.append(
            f"Mutation kill rate {task.mutation_kill_rate:.1%} below threshold {min_kill_rate:.0%}"
        )
    return task


def run_orthogonality_matrix(
    tasks: list[CandidateTask],
    image_tag: str = "click-task-factory-base:8.5.1",
) -> dict[str, dict[str, float]]:
    """Evaluate all NxN pairs (patch_i x tests_j) in Linux Docker to prove zero cross-task overlap."""
    if not tasks:
        return {}

    ensure_base_docker_image(Path(tasks[0].task_dir) / "environment", image_tag=image_tag)

    with tempfile.TemporaryDirectory(prefix="tf_matrix_") as tmp:
        work = Path(tmp)
        entries = []
        for idx, t in enumerate(tasks):
            tdir = Path(t.task_dir)
            patch_name = f"patch_{idx}_{t.slug}.diff"
            test_name = f"test_{idx}_{t.test_filename}"
            f2p_name = f"f2p_{idx}.json"
            reward_py = work / "reward.py"
            if not reward_py.exists():
                reward_py.write_text((tdir / "tests" / "reward.py").read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
            (work / patch_name).write_text((tdir / "solution" / "reference.diff").read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
            (work / test_name).write_text((tdir / "tests" / "feature" / t.test_filename).read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
            (work / f2p_name).write_text(json.dumps(t.fail_to_pass), encoding="utf-8", newline="\n")
            entries.append(
                {
                    "slug": t.slug,
                    "patch_file": patch_name,
                    "test_file": test_name,
                    "orig_test_name": t.test_filename,
                    "f2p_file": f2p_name,
                    "oracle_reward": t.oracle_reward,
                }
            )

        (work / "entries.json").write_text(json.dumps(entries), encoding="utf-8", newline="\n")

        matrix_script = '''
import json, subprocess, pathlib, shutil
subprocess.run(["git", "config", "--global", "--add", "safe.directory", "/app"], check=True)
work = pathlib.Path("/work")
entries = json.loads((work / "entries.json").read_text())
matrix = {}

for i, patch_task in enumerate(entries):
    row = {}
    subprocess.run(["git", "-C", "/app", "checkout", "--", "."], check=True)
    subprocess.run(["git", "-C", "/app", "clean", "-fdx", "--", "src", "tests"], check=True)
    subprocess.run(["git", "-C", "/app", "apply", "--whitespace=nowarn", f"/work/{patch_task['patch_file']}"], check=True)

    for j, test_task in enumerate(entries):
        if i == j and patch_task["oracle_reward"] == 1.0:
            row[test_task["slug"]] = 1.0
            continue
        subprocess.run(["git", "-C", "/app", "checkout", "--", "tests"], check=True)
        subprocess.run(["git", "-C", "/app", "clean", "-fdx", "--", "tests"], check=True)
        shutil.copy2(f"/work/{test_task['test_file']}", f"/app/tests/{test_task['orig_test_name']}")
        pt = subprocess.run(
            ["python", "-m", "pytest", "-p", "no:cacheprovider", "-rA", "--tb=short", "--continue-on-collection-errors", f"tests/{test_task['orig_test_name']}"],
            cwd="/app",
            capture_output=True,
            text=True,
        )
        out_txt = work / f"pytest_{i}_{j}.txt"
        out_txt.write_text(pt.stdout + "\\n" + pt.stderr)
        out_dir = work / f"out_{i}_{j}"
        out_dir.mkdir(exist_ok=True)
        subprocess.run(
            ["python", "/work/reward.py", str(out_txt), f"/work/{test_task['f2p_file']}", "/work/empty_p2p.json", str(out_dir), str(pt.returncode)],
            check=True,
        )
        rw = float((out_dir / "reward.txt").read_text().strip())
        row[test_task["slug"]] = rw
    matrix[patch_task["slug"]] = row

(work / "matrix.json").write_text(json.dumps(matrix, indent=2))
'''
        (work / "empty_p2p.json").write_text("[]", encoding="utf-8", newline="\n")
        (work / "run_matrix.py").write_text(matrix_script, encoding="utf-8", newline="\n")

        proc = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "-v",
                f"{work.resolve()}:/work",
                image_tag,
                "python",
                "/work/run_matrix.py",
            ],
            capture_output=True,
            text=True,
            timeout=300,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"Docker matrix runner failed (rc={proc.returncode}):\n{proc.stdout}\n{proc.stderr}"
            )
        return json.loads((work / "matrix.json").read_text(encoding="utf-8"))
