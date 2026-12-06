"""Harbor 0.25.x task bundle packager with tamper-resistant separate verification."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

from task_factory.config import (
    DEFAULT_BASE_COMMIT,
    DEFAULT_LICENSE,
    DEFAULT_REPO_URL,
    CandidateTask,
)

# Pinned multi-arch manifest digest for python:3.12-slim so `harbor lint` unpinned-image passes.
DEFAULT_DOCKER_IMAGE = (
    "python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
)


def _write_lf(path: Path, content: str, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    if executable:
        try:
            current = path.stat().st_mode
            path.chmod(current | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        except OSError:
            pass


def _render_dockerfile(repo_url: str, base_commit: str, docker_image: str) -> str:
    return (
        f"FROM {docker_image}\n\n"
        "RUN apt-get update && apt-get install -y --no-install-recommends \\\n"
        "    git \\\n"
        "    less \\\n"
        "    ca-certificates \\\n"
        "    && rm -rf /var/lib/apt/lists/*\n\n"
        "WORKDIR /app\n\n"
        f"RUN git clone --quiet {repo_url} /app \\\n"
        f"    && git checkout --quiet {base_commit} \\\n"
        "    && rm -rf .git \\\n"
        "    && git init -q \\\n"
        '    && git config user.email "benchmark@example.com" \\\n'
        '    && git config user.name "Benchmark" \\\n'
        "    && git add -A \\\n"
        '    && git commit -q -m "pinned base snapshot"\n\n'
        "RUN pip install --no-cache-dir -e . pytest==8.4.1 \\\n"
        "    && useradd -m -u 1000 -s /bin/bash agent \\\n"
        "    && chown -R 1000:1000 /app\n"
    )


def _render_task_toml(
    task: CandidateTask,
    repo_url: str,
    base_commit: str,
    license_name: str,
) -> str:
    archetype = task.archetype.replace('"', '\\"')
    bshape = (task.behavior_shape or (task.contract.behavior_shape if task.contract else "")).replace('"', '\\"')
    title = (task.contract.title if task.contract else task.slug).replace('"', '\\"')
    return (
        'schema_version = "1.4"\n'
        'artifacts = ["/app/src"]\n\n'
        "[metadata]\n"
        f'slug = "{task.slug}"\n'
        f'title = "{title}"\n'
        f'repository = "{repo_url}"\n'
        f'base_commit = "{base_commit}"\n'
        f'license = "{license_name}"\n'
        f'archetype = "{archetype}"\n'
        f'behavior_shape = "{bshape}"\n'
        f'slot_id = "{task.slot_id}"\n'
        'generator = "click-task-factory"\n\n'
        "[verifier]\n"
        'environment_mode = "separate"\n'
        "timeout_sec = 600.0\n\n"
        "[agent]\n"
        "timeout_sec = 900.0\n"
        'user = "1000:1000"\n\n'
        "[environment]\n"
        'workdir = "/app"\n'
        "build_timeout_sec = 900.0\n"
    )


def _render_solve_sh(reference_diff: str) -> str:
    marker = "__CLICK_TASK_FACTORY_PATCH_EOF__"
    diff_body = reference_diff if reference_diff.endswith("\n") else reference_diff + "\n"
    return (
        "#!/bin/bash\n"
        "set -euo pipefail\n\n"
        "cd /app\n"
        f"cat <<'{marker}' > /tmp/reference.diff\n"
        f"{diff_body}"
        f"{marker}\n"
        "git apply --whitespace=nowarn /tmp/reference.diff\n"
        "rm -f /tmp/reference.diff\n"
    )


def _render_test_sh(test_filename: str) -> str:
    feature_rel = f"tests/{test_filename}"
    return (
        "#!/bin/bash\n"
        "set -u\n\n"
        "mkdir -p /logs/verifier\n"
        "cd /app\n\n"
        "# Restore pristine upstream tests/ from the orphan snapshot and overlay feature tests.\n"
        'ROOT_COMMIT="$(git rev-list --max-parents=0 HEAD | tail -n 1)"\n'
        'git checkout --quiet "$ROOT_COMMIT" -- tests\n'
        "git clean --quiet -fdx -- tests\n"
        "cp -r /tests/feature/. tests/\n\n"
        "python - <<'__RUN_PYTEST__' > /logs/verifier/pytest.txt 2>&1\n"
        "import json, os, sys\n"
        'p2p = json.loads(open("/tests/pass_to_pass.json", encoding="utf-8").read())\n'
        "if 0 < len(p2p) <= 250:\n"
        "    seen = set()\n"
        f"    targets = [{feature_rel!r}]\n"
        "    for nid in p2p:\n"
        '        base_nid = nid.split("[", 1)[0]\n'
        "        if base_nid not in seen:\n"
        "            seen.add(base_nid)\n"
        "            targets.append(base_nid)\n"
        "else:\n"
        '    targets = ["tests"]\n'
        "os.execvp(\n"
        "    sys.executable,\n"
        '    [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-rA", "--tb=short", "--continue-on-collection-errors", *targets],\n'
        ")\n"
        "__RUN_PYTEST__\n"
        "PYTEST_RC=$?\n\n"
        "python /tests/reward.py \\\n"
        "    /logs/verifier/pytest.txt \\\n"
        "    /tests/fail_to_pass.json \\\n"
        "    /tests/pass_to_pass.json \\\n"
        "    /logs/verifier \\\n"
        '    "$PYTEST_RC"\n'
    )


_REWARD_PY = '''"""Harbor verifier reward calculator with ImportError-safe pytest -rA parsing."""

from __future__ import annotations

import json
import sys
from pathlib import Path

_STATUSES = ("PASSED", "FAILED", "ERROR", "XFAIL", "XPASS", "SKIPPED")


def parse_pytest_report(report_text: str) -> tuple[dict[str, str], set[str]]:
    """Return ({node_id: status}, {collection_error_file})."""
    statuses: dict[str, str] = {}
    error_files: set[str] = set()
    lines = report_text.splitlines()

    # Prefer the `-rA` summary section when present so traceback lines cannot match.
    start_idx = 0
    for idx, line in enumerate(lines):
        if "short test summary info" in line:
            start_idx = idx + 1
            break

    for raw in lines[start_idx:]:
        line = raw.rstrip("\\r\\n")
        matched_status = None
        for st in _STATUSES:
            prefix = f"{st} "
            if line.startswith(prefix):
                matched_status = st
                rest = line[len(prefix) :].strip()
                break
        if matched_status is None or not rest:
            continue

        if matched_status in ("PASSED", "XFAIL", "XPASS"):
            target = rest
        else:
            if "] - " in rest:
                target = rest[: rest.index("] - ") + 1]
            elif " - " in rest:
                target = rest.split(" - ", 1)[0].strip()
            else:
                target = rest

        if "::" in target:
            prev = statuses.get(target)
            if prev not in ("FAILED", "ERROR"):
                statuses[target] = matched_status
        elif matched_status == "ERROR":
            error_files.add(target.rstrip(":"))

    return statuses, error_files


def evaluate_node_id(
    node_id: str,
    statuses: dict[str, str],
    error_files: set[str],
    allow_param_expansion: bool = True,
) -> str:
    file_part = node_id.split("::", 1)[0]
    if file_part in error_files:
        return "FAILED"
    if node_id in statuses:
        return statuses[node_id]
    if allow_param_expansion:
        prefix = f"{node_id}["
        matches = [st for nid, st in statuses.items() if nid.startswith(prefix)]
        if matches:
            if any(st in ("FAILED", "ERROR") for st in matches):
                return "FAILED"
            if all(st == "PASSED" for st in matches):
                return "PASSED"
    return "MISSING"


def compute_reward(
    report_text: str,
    fail_to_pass: list[str],
    pass_to_pass: list[str],
) -> dict:
    statuses, error_files = parse_pytest_report(report_text)

    f2p_passed: list[str] = []
    f2p_failed: list[str] = []
    for nid in fail_to_pass:
        st = evaluate_node_id(nid, statuses, error_files, allow_param_expansion=True)
        if st == "PASSED":
            f2p_passed.append(nid)
        else:
            f2p_failed.append(f"{nid} ({st})")

    p2p_failed: list[str] = []
    for nid in pass_to_pass:
        st = evaluate_node_id(nid, statuses, error_files, allow_param_expansion=False)
        if st != "PASSED":
            p2p_failed.append(f"{nid} ({st})")

    if not fail_to_pass:
        reward = 0.0
    elif p2p_failed:
        reward = 0.0
    else:
        reward = round(len(f2p_passed) / len(fail_to_pass), 6)

    return {
        "reward": float(reward),
        "f2p_passed": len(f2p_passed),
        "f2p_total": len(fail_to_pass),
        "f2p_failed": f2p_failed,
        "p2p_total": len(pass_to_pass),
        "p2p_failed": p2p_failed[:25],
        "collection_error_files": sorted(error_files),
    }


def main(argv: list[str]) -> int:
    if len(argv) < 5:
        print("Usage: reward.py <pytest.txt> <f2p.json> <p2p.json> <out_dir> [rc]", file=sys.stderr)
        return 2

    pytest_path = Path(argv[1])
    f2p_path = Path(argv[2])
    p2p_path = Path(argv[3])
    out_dir = Path(argv[4])
    out_dir.mkdir(parents=True, exist_ok=True)

    report_text = pytest_path.read_text(encoding="utf-8", errors="replace") if pytest_path.exists() else ""
    fail_to_pass = json.loads(f2p_path.read_text(encoding="utf-8"))
    pass_to_pass = json.loads(p2p_path.read_text(encoding="utf-8"))

    details = compute_reward(report_text, fail_to_pass, pass_to_pass)
    reward_val = float(details["reward"])

    # Harbor validates every value in reward.json as numeric; keep non-numeric details separate.
    (out_dir / "reward.txt").write_text(f"{reward_val}\\n", encoding="utf-8")
    (out_dir / "reward.json").write_text(json.dumps({"reward": reward_val}, indent=2) + "\\n", encoding="utf-8")
    (out_dir / "details.json").write_text(json.dumps(details, indent=2) + "\\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
'''


def package_task(
    task: CandidateTask,
    out_dir: Path,
    pass_to_pass_ids: list[str],
    repo_url: str = DEFAULT_REPO_URL,
    base_commit: str = DEFAULT_BASE_COMMIT,
    license_name: str = DEFAULT_LICENSE,
    docker_image: str = DEFAULT_DOCKER_IMAGE,
) -> Path:
    """Emit a complete Harbor 0.25.x task package directory for one CandidateTask."""
    if not task.instruction_md.strip():
        raise ValueError(f"Task {task.slug} has empty instruction_md.")
    if not task.test_filename or not task.test_code.strip():
        raise ValueError(f"Task {task.slug} is missing feature test code.")
    if not task.fail_to_pass:
        raise ValueError(f"Task {task.slug} has empty fail_to_pass list.")
    if not task.reference_diff.strip():
        raise ValueError(f"Task {task.slug} has empty reference_diff.")

    task_dir = out_dir / task.slug
    task_dir.mkdir(parents=True, exist_ok=True)

    instruction_text = task.instruction_md.strip() + "\n"
    _write_lf(task_dir / "instruction.md", instruction_text)
    _write_lf(
        task_dir / "task.toml",
        _render_task_toml(task, repo_url=repo_url, base_commit=base_commit, license_name=license_name),
    )
    _write_lf(
        task_dir / "environment" / "Dockerfile",
        _render_dockerfile(repo_url=repo_url, base_commit=base_commit, docker_image=docker_image),
    )
    _write_lf(task_dir / "solution" / "reference.diff", task.reference_diff.rstrip() + "\n")
    _write_lf(task_dir / "solution" / "solve.sh", _render_solve_sh(task.reference_diff), executable=True)

    effective_p2p = list(task.pass_to_pass_ids) if task.pass_to_pass_ids else list(pass_to_pass_ids)
    _write_lf(task_dir / "tests" / "test.sh", _render_test_sh(task.test_filename), executable=True)
    _write_lf(task_dir / "tests" / "reward.py", _REWARD_PY)
    _write_lf(task_dir / "tests" / "feature" / task.test_filename, task.test_code.rstrip() + "\n")
    _write_lf(
        task_dir / "tests" / "fail_to_pass.json",
        json.dumps(task.fail_to_pass, indent=2) + "\n",
    )
    _write_lf(
        task_dir / "tests" / "pass_to_pass.json",
        json.dumps(effective_p2p, indent=2) + "\n",
    )

    task.task_dir = str(task_dir)
    task.pass_to_pass_ids = effective_p2p
    task.pass_to_pass_count = len(effective_p2p)
    return task_dir
