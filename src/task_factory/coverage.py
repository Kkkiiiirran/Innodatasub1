"""Per-test coverage map collector (Docker) and AST-span regression slice selector."""

from __future__ import annotations

import ast
import json
import math
import re
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

from task_factory.config import DEFAULT_BASE_COMMIT, DEFAULT_REPO_URL

_HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")

_MODULE_TEST_HINTS: dict[str, tuple[str, ...]] = {
    "src/click/types.py": ("tests/test_types/",),
    "src/click/parser.py": ("tests/test_parser.py", "tests/test_options.py", "tests/test_arguments.py"),
    "src/click/core.py": (
        "tests/test_commands.py",
        "tests/test_options.py",
        "tests/test_context.py",
        "tests/test_chain.py",
        "tests/test_basic.py",
    ),
    "src/click/formatting.py": ("tests/test_formatting.py", "tests/test_basic.py"),
    "src/click/testing.py": ("tests/test_testing.py",),
    "src/click/termui.py": ("tests/test_termui.py", "tests/test_utils/test_prompt.py", "tests/test_utils/test_confirm.py"),
    "src/click/shell_completion.py": ("tests/test_shell_completion.py",),
    "src/click/exceptions.py": ("tests/test_exceptions/", "tests/test_basic.py"),
    "src/click/decorators.py": ("tests/test_command_decorators.py", "tests/test_options.py"),
}


def _docker_image_exists(image_tag: str) -> bool:
    proc = subprocess.run(
        ["docker", "image", "inspect", image_tag],
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0


def build_coverage_map(
    repo_url: str = DEFAULT_REPO_URL,
    base_commit: str = DEFAULT_BASE_COMMIT,
    cache_path: Path = Path(".cache/click_coverage.json"),
    force: bool = False,
    image_tag: str = "click-task-factory-base:8.5.1",
) -> dict:
    """Run Click's baseline suite once in Linux Docker with per-test coverage contexts and cache it."""
    if cache_path.exists() and not force:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        if (
            data.get("base_commit") == base_commit
            and data.get("pass_to_pass")
            and data.get("line_to_tests")
            and data.get("base_health_passed")
        ):
            return data

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    use_cached_base = _docker_image_exists(image_tag)

    cov_plugin = '''
import coverage

cov = coverage.Coverage(source=["/app/src/click"], data_file="/work/.coverage", config_file=False, branch=False)
cov.start()

def pytest_runtest_setup(item):
    cov.switch_context(item.nodeid)

def pytest_runtest_logfinish(nodeid, location):
    cov.switch_context("")

def pytest_sessionfinish(session, exitstatus):
    cov.stop()
    cov.save()
'''

    with tempfile.TemporaryDirectory(prefix="tf_cov_") as tmp:
        work = Path(tmp)
        (work / "cov_plugin.py").write_text(cov_plugin, encoding="utf-8", newline="\n")

        setup_cmds = ""
        if not use_cached_base:
            setup_cmds = (
                "apt-get update -qq && "
                "apt-get install -y -qq --no-install-recommends git less ca-certificates >/dev/null && "
                f"git clone --quiet {repo_url} /app && cd /app && git checkout --quiet {base_commit} && "
                "pip install --no-cache-dir -q -e . pytest==8.4.1 && "
            )
            chosen_image = "python:3.12-slim"
        else:
            chosen_image = image_tag

        script = (
            setup_cmds
            + "cd /app && "
            + "pip install --no-cache-dir -q coverage && "
            + "PYTHONPATH=/work python -m pytest -p no:cacheprovider -p cov_plugin -rA -q tests "
            + "> /work/pytest_base.txt 2>&1; "
            + "RC=$?; "
            + "COVERAGE_FILE=/work/.coverage python -m coverage json --show-contexts -o /work/cov.json >/dev/null 2>&1 || true; "
            + "exit $RC"
        )

        proc = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "-v",
                f"{work.resolve()}:/work",
                chosen_image,
                "bash",
                "-lc",
                script,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=900,
        )
        pytest_out = (work / "pytest_base.txt").read_text(encoding="utf-8", errors="replace") if (work / "pytest_base.txt").exists() else ""
        if proc.returncode != 0:
            raise RuntimeError(
                f"Base health + coverage pytest run failed (rc={proc.returncode}):\n"
                f"{pytest_out[-3000:]}\n{proc.stderr[-1000:]}"
            )

        passed_ids: list[str] = []
        for line in pytest_out.splitlines():
            if line.startswith("PASSED ") and "::" in line:
                passed_ids.append(line[len("PASSED ") :].strip())
        if not passed_ids:
            raise RuntimeError(f"No PASSED tests extracted from coverage run:\n{pytest_out[-2000:]}")

        cov_path = work / "cov.json"
        if not cov_path.is_file():
            raise RuntimeError("Coverage JSON /work/cov.json was not produced in Docker container.")
        raw_cov = json.loads(cov_path.read_text(encoding="utf-8"))

    test_index = {nid: idx for idx, nid in enumerate(passed_ids)}
    line_to_tests: dict[str, dict[str, list[int]]] = {}
    for raw_file, info in (raw_cov.get("files") or {}).items():
        norm = raw_file.replace("\\", "/")
        if "/src/click/" in norm:
            rel = "src/click/" + norm.split("/src/click/", 1)[1]
        elif norm.startswith("src/click/"):
            rel = norm
        else:
            continue
        contexts = info.get("contexts") or {}
        file_lines: dict[str, list[int]] = {}
        for ln_str, ctx_list in contexts.items():
            idxs: list[int] = []
            for ctx in ctx_list:
                if not ctx:
                    continue
                nid = ctx.split("|", 1)[0]
                if nid in test_index:
                    idxs.append(test_index[nid])
            if idxs:
                file_lines[str(ln_str)] = sorted(set(idxs))
        if file_lines:
            line_to_tests[rel] = file_lines

    payload = {
        "repo_url": repo_url,
        "base_commit": base_commit,
        "base_health_passed": True,
        "pass_to_pass_count": len(passed_ids),
        "pass_to_pass": passed_ids,
        "line_to_tests": line_to_tests,
    }
    cache_path.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    return payload


def parse_diff_old_hunks(reference_diff: str) -> dict[str, list[tuple[int, int]]]:
    """Extract baseline (a/) line ranges (old_start, old_end) for each modified file in unified diff."""
    hunks: dict[str, list[tuple[int, int]]] = {}
    current_file: str | None = None
    for line in reference_diff.splitlines():
        if line.startswith("--- a/"):
            current_file = line[len("--- a/") :].strip()
            hunks.setdefault(current_file, [])
            continue
        if line.startswith("+++ b/"):
            bfile = line[len("+++ b/") :].strip()
            if current_file is None:
                current_file = bfile
                hunks.setdefault(current_file, [])
            continue
        m = _HUNK_HEADER_RE.match(line)
        if m and current_file is not None:
            old_start = max(1, int(m.group(1)))
            old_count = int(m.group(2)) if m.group(2) is not None else 1
            old_end = max(old_start, old_start + max(old_count, 1) - 1)
            hunks[current_file].append((old_start, old_end))
    return {k: v for k, v in hunks.items() if v}


def _enclosing_spans(source: str, ranges: list[tuple[int, int]]) -> tuple[set[int], set[int]]:
    """Return (direct_hunk_lines, enclosing_ast_span_lines) for baseline file."""
    direct: set[int] = set()
    enclosing: set[int] = set()
    lines = source.splitlines()
    max_ln = len(lines)
    for lo, hi in ranges:
        for ln in range(max(1, lo - 4), min(max_ln, hi + 4) + 1):
            direct.add(ln)

    try:
        tree = ast.parse(source)
    except SyntaxError:
        return direct, direct

    for node in tree.body:
        n_lo = node.lineno
        n_hi = node.end_lineno or n_lo
        if isinstance(node, ast.ClassDef):
            method_hit = False
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    c_lo = child.lineno
                    c_hi = child.end_lineno or c_lo
                    if any(not (hi < c_lo or lo > c_hi) for lo, hi in ranges):
                        method_hit = True
                        enclosing.update(range(c_lo, c_hi + 1))
            if not method_hit and any(not (hi < n_lo or lo > n_hi) for lo, hi in ranges):
                enclosing.update(range(n_lo, min(n_hi, n_lo + 60) + 1))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if any(not (hi < n_lo or lo > n_hi) for lo, hi in ranges):
                enclosing.update(range(n_lo, n_hi + 1))

    if not enclosing:
        enclosing = set(direct)
    return direct, enclosing


def select_regression_slice(
    coverage_data: dict,
    repo_path: Path,
    reference_diff: str,
    cap: int = 80,
    min_slice: int = 15,
    extra_traps: list[str] | None = None,
) -> list[str]:
    """Select up to `cap` coverage-relevant baseline tests using inverse-frequency line scoring."""
    pass_to_pass: list[str] = list(coverage_data.get("pass_to_pass") or [])
    line_to_tests: dict[str, dict[str, list[int]]] = coverage_data.get("line_to_tests") or {}
    if not pass_to_pass:
        return []

    valid_set = set(pass_to_pass)
    hunks = parse_diff_old_hunks(reference_diff)
    if not hunks:
        return pass_to_pass[:cap]

    scores: defaultdict[str, float] = defaultdict(float)
    touched_files = list(hunks.keys())

    for rel, ranges in hunks.items():
        fpath = repo_path / rel
        file_cov = line_to_tests.get(rel) or {}
        if fpath.is_file():
            direct, enclosing = _enclosing_spans(fpath.read_text(encoding="utf-8"), ranges)
        else:
            direct, enclosing = set(), set()

        for ln in enclosing | direct:
            idxs = file_cov.get(str(ln))
            if not idxs:
                continue
            weight = (3.0 if ln in direct else 1.0) / math.sqrt(max(1, len(idxs)))
            for idx in idxs:
                if 0 <= idx < len(pass_to_pass):
                    scores[pass_to_pass[idx]] += weight

        # Module test-file affinity bonus (important for module-level class additions like new ParamType)
        hints = _MODULE_TEST_HINTS.get(rel, ())
        if hints:
            for nid in pass_to_pass:
                if any(nid.startswith(h) for h in hints):
                    scores[nid] += 0.35
        # If no lines in enclosing span had hits (e.g., appended class at EOF), score all covered lines in module
        if not any(file_cov.get(str(ln)) for ln in enclosing | direct) and file_cov:
            for idxs in file_cov.values():
                if len(idxs) > 400:
                    continue
                w = 0.2 / math.sqrt(max(1, len(idxs)))
                for idx in idxs:
                    if 0 <= idx < len(pass_to_pass):
                        scores[pass_to_pass[idx]] += w

    selected: list[str] = []
    seen: set[str] = set()

    def _add(nid: str) -> None:
        if nid in valid_set and nid not in seen and len(selected) < cap:
            seen.add(nid)
            selected.append(nid)

    # Always keep any regression traps uncovered by jury first
    for trap in extra_traps or []:
        _add(trap)

    # Keep Click's light-import guard whenever startup modules are modified
    if any(rel != "src/click/testing.py" for rel in touched_files):
        _add("tests/test_imports.py::test_light_imports")

    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    for nid, _ in ranked:
        _add(nid)
        if len(selected) >= cap:
            break

    # Guarantee minimum slice size using module-hinted tests if sparse
    if len(selected) < min(min_slice, cap):
        for rel in touched_files:
            for h in _MODULE_TEST_HINTS.get(rel, ()):
                for nid in pass_to_pass:
                    if nid.startswith(h):
                        _add(nid)
                        if len(selected) >= min(min_slice, cap):
                            break
                if len(selected) >= min(min_slice, cap):
                    break

    if len(selected) < min(min_slice, cap):
        for nid in pass_to_pass:
            _add(nid)
            if len(selected) >= min(min_slice, cap):
                break

    return selected
