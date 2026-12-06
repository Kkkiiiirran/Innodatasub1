"""Diff-scoped Python AST mutator and fast Linux-Docker mutation evaluator."""

from __future__ import annotations

import ast
import difflib
import json
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from task_factory.config import MutationRecord

_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


@dataclass
class GeneratedMutant:
    mutant_id: str
    operator: str
    description: str
    file_path: str
    mutated_source: str
    unified_diff: str


def parse_changed_lines(reference_diff: str) -> dict[str, set[int]]:
    """Extract added/modified line numbers per file from a unified git diff."""
    changed: dict[str, set[int]] = {}
    current_file: str | None = None
    cur_line = 0

    for line in reference_diff.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[len("+++ b/") :].strip()
            changed.setdefault(current_file, set())
            continue
        m = _HUNK_RE.match(line)
        if m and current_file is not None:
            cur_line = int(m.group(1))
            continue
        if current_file is None:
            continue
        if line.startswith("+") and not line.startswith("+++"):
            changed[current_file].add(cur_line)
            cur_line += 1
        elif line.startswith("-") and not line.startswith("---"):
            continue
        elif line.startswith("\\"):
            continue
        else:
            cur_line += 1

    return {k: v for k, v in changed.items() if v}


def _line_offsets(source: str) -> list[int]:
    offsets = [0]
    for line in source.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    return offsets


def _node_span(source: str, offsets: list[int], node: ast.AST) -> tuple[int, int] | None:
    lineno = getattr(node, "lineno", None)
    col = getattr(node, "col_offset", None)
    end_lineno = getattr(node, "end_lineno", None)
    end_col = getattr(node, "end_col_offset", None)
    if lineno is None or col is None or end_lineno is None or end_col is None:
        return None
    if lineno - 1 >= len(offsets) or end_lineno - 1 >= len(offsets):
        return None
    # AST col_offset is UTF-8 byte offset within the line
    lines = source.splitlines(keepends=True)
    start_line_bytes = lines[lineno - 1].encode("utf-8")
    end_line_bytes = lines[end_lineno - 1].encode("utf-8")
    start_char = len(start_line_bytes[:col].decode("utf-8", errors="replace"))
    end_char = len(end_line_bytes[:end_col].decode("utf-8", errors="replace"))
    return offsets[lineno - 1] + start_char, offsets[end_lineno - 1] + end_char


def _splice(source: str, start: int, end: int, replacement: str) -> str:
    return source[:start] + replacement + source[end:]


def _apply_patch_in_temp(repo_path: Path, reference_diff: str) -> dict[str, str]:
    changed_files = list(parse_changed_lines(reference_diff).keys())
    with tempfile.TemporaryDirectory(prefix="tf_mut_src_") as tmp:
        work = Path(tmp)
        subprocess.run(
            ["git", "clone", "--quiet", "--no-hardlinks", str(repo_path), str(work)],
            check=True,
            capture_output=True,
            text=True,
        )
        diff_file = work / ".tf_ref.diff"
        diff_file.write_text(reference_diff, encoding="utf-8", newline="\n")
        subprocess.run(
            ["git", "-C", str(work), "apply", "--whitespace=nowarn", str(diff_file)],
            check=True,
            capture_output=True,
            text=True,
        )
        return {
            rel: (work / rel).read_text(encoding="utf-8")
            for rel in changed_files
            if (work / rel).is_file()
        }


def generate_diff_scoped_mutants(
    repo_path: Path,
    reference_diff: str,
    max_mutants: int = 6,
) -> list[GeneratedMutant]:
    """Generate up to `max_mutants` AST-valid mutants strictly inside changed feature lines."""
    changed_map = parse_changed_lines(reference_diff)
    if not changed_map:
        return []

    patched_sources = _apply_patch_in_temp(repo_path, reference_diff)
    candidates_by_op: dict[str, list[GeneratedMutant]] = {}
    seen_sources: set[tuple[str, str]] = set()
    counter = 0

    def add_candidate(rel: str, op: str, desc: str, patched: str, mutated: str) -> None:
        nonlocal counter
        if mutated == patched or (rel, mutated) in seen_sources:
            return
        try:
            ast.parse(mutated, filename=rel)
        except SyntaxError:
            return
        seen_sources.add((rel, mutated))
        counter += 1
        diff_lines = list(
            difflib.unified_diff(
                patched.splitlines(keepends=True),
                mutated.splitlines(keepends=True),
                fromfile=f"a/{rel}",
                tofile=f"b/{rel}",
                n=2,
            )
        )
        # Ensure `git apply` sees proper git header
        git_diff = f"diff --git a/{rel} b/{rel}\n" + "".join(diff_lines)
        candidates_by_op.setdefault(op, []).append(
            GeneratedMutant(
                mutant_id=f"M{counter:02d}_{op}",
                operator=op,
                description=desc,
                file_path=rel,
                mutated_source=mutated,
                unified_diff=git_diff,
            )
        )

    cmp_flip = {
        ast.Eq: "!=",
        ast.NotEq: "==",
        ast.Lt: ">=",
        ast.LtE: ">",
        ast.Gt: "<=",
        ast.GtE: "<",
        ast.In: "not in",
        ast.NotIn: "in",
        ast.Is: "is not",
        ast.IsNot: "is",
    }

    for rel, patched in patched_sources.items():
        lines_changed = changed_map.get(rel, set())
        if not lines_changed:
            continue
        offsets = _line_offsets(patched)
        tree = ast.parse(patched, filename=rel)

        for node in ast.walk(tree):
            lineno = getattr(node, "lineno", None)
            if lineno is None or lineno not in lines_changed:
                continue

            # 1. Flip comparison operator
            if isinstance(node, ast.Compare) and len(node.ops) == 1 and len(node.comparators) == 1:
                op_type = type(node.ops[0])
                if op_type in cmp_flip:
                    span = _node_span(patched, offsets, node)
                    left_src = ast.get_source_segment(patched, node.left)
                    right_src = ast.get_source_segment(patched, node.comparators[0])
                    if span and left_src and right_src:
                        mutated = _splice(
                            patched,
                            span[0],
                            span[1],
                            f"{left_src} {cmp_flip[op_type]} {right_src}",
                        )
                        add_candidate(
                            rel,
                            "InvertCompare",
                            f"{rel}:{lineno} flipped comparison to '{cmp_flip[op_type]}'",
                            patched,
                            mutated,
                        )

            # 2. Invert `if cond:` guard condition
            elif isinstance(node, ast.If):
                span = _node_span(patched, offsets, node.test)
                test_src = ast.get_source_segment(patched, node.test)
                if span and test_src:
                    if isinstance(node.test, ast.UnaryOp) and isinstance(node.test.op, ast.Not):
                        inner = ast.get_source_segment(patched, node.test.operand)
                        replacement = inner or f"not ({test_src})"
                    else:
                        replacement = f"not ({test_src})"
                    mutated = _splice(patched, span[0], span[1], replacement)
                    add_candidate(
                        rel,
                        "InvertIfCond",
                        f"{rel}:{lineno} negated `if` guard condition",
                        patched,
                        mutated,
                    )

            # 3. Flip `and` <-> `or`
            elif isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
                span = _node_span(patched, offsets, node)
                parts = [ast.get_source_segment(patched, v) for v in node.values]
                if span and all(parts):
                    new_kw = "or" if isinstance(node.op, ast.And) else "and"
                    joined = f" {new_kw} ".join(parts)  # type: ignore[arg-type]
                    mutated = _splice(patched, span[0], span[1], f"({joined})")
                    add_candidate(
                        rel,
                        "FlipBoolOp",
                        f"{rel}:{lineno} flipped boolean operator to '{new_kw}'",
                        patched,
                        mutated,
                    )

            # 4. Drop validation `raise ...`
            elif isinstance(node, ast.Raise):
                span = _node_span(patched, offsets, node)
                if span:
                    mutated = _splice(patched, span[0], span[1], "pass")
                    add_candidate(
                        rel,
                        "DropRaise",
                        f"{rel}:{lineno} replaced `raise` guard with `pass`",
                        patched,
                        mutated,
                    )

            # 5. Tamper non-None `return expr` -> `return None`
            elif isinstance(node, ast.Return) and node.value is not None:
                if not (isinstance(node.value, ast.Constant) and node.value.value is None):
                    span = _node_span(patched, offsets, node)
                    if span:
                        mutated = _splice(patched, span[0], span[1], "return None")
                        add_candidate(
                            rel,
                            "TamperReturn",
                            f"{rel}:{lineno} mutated `return` value to `None`",
                            patched,
                            mutated,
                        )

            # 6. Flip boolean / integer constants
            elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
                span = _node_span(patched, offsets, node)
                if span:
                    rep = "False" if node.value else "True"
                    mutated = _splice(patched, span[0], span[1], rep)
                    add_candidate(
                        rel,
                        "FlipBoolConst",
                        f"{rel}:{lineno} flipped boolean constant {node.value} -> {rep}",
                        patched,
                        mutated,
                    )

            # 7. Flip `+` <-> `-`
            elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
                span = _node_span(patched, offsets, node)
                left_s = ast.get_source_segment(patched, node.left)
                right_s = ast.get_source_segment(patched, node.right)
                # Skip string concatenation when flipping + to -? No, keep it — if it breaks or raises TypeError, tests catch it cleanly!
                if span and left_s and right_s and not (
                    isinstance(node.left, ast.Constant) and isinstance(node.left.value, str)
                ):
                    op_ch = "-" if isinstance(node.op, ast.Add) else "+"
                    mutated = _splice(patched, span[0], span[1], f"({left_s} {op_ch} {right_s})")
                    add_candidate(
                        rel,
                        "FlipBinOp",
                        f"{rel}:{lineno} flipped arithmetic operator to '{op_ch}'",
                        patched,
                        mutated,
                    )

    # Round-robin across operator categories so selected mutants span diverse behaviors
    selected: list[GeneratedMutant] = []
    op_queues = [list(v) for v in candidates_by_op.values() if v]
    while op_queues and len(selected) < max_mutants:
        next_queues: list[list[GeneratedMutant]] = []
        for q in op_queues:
            if len(selected) >= max_mutants:
                break
            selected.append(q.pop(0))
            if q:
                next_queues.append(q)
        op_queues = next_queues

    return selected


def ensure_base_docker_image(dockerfile_dir: Path, image_tag: str = "click-task-factory-base:8.5.1") -> str:
    """Build or reuse cached Docker image from a task's environment/Dockerfile."""
    subprocess.run(
        ["docker", "build", "-q", "-t", image_tag, str(dockerfile_dir)],
        check=True,
        capture_output=True,
        text=True,
    )
    return image_tag


def evaluate_mutants_in_docker(
    task_dir: Path,
    mutants: list[GeneratedMutant],
    test_filename: str,
    image_tag: str = "click-task-factory-base:8.5.1",
) -> tuple[list[MutationRecord], GeneratedMutant | None]:
    """Run all mutants inside a single fast Docker container and return records + first survivor."""
    if not mutants:
        return [], None

    ensure_base_docker_image(task_dir / "environment", image_tag=image_tag)

    with tempfile.TemporaryDirectory(prefix="tf_mut_eval_") as tmp:
        work = Path(tmp)
        (work / test_filename).write_text(
            (task_dir / "tests" / "feature" / test_filename).read_text(encoding="utf-8"),
            encoding="utf-8",
            newline="\n",
        )
        manifest = []
        for m in mutants:
            diff_name = f"{m.mutant_id}.diff"
            (work / diff_name).write_text(m.unified_diff, encoding="utf-8", newline="\n")
            manifest.append(
                {
                    "mutant_id": m.mutant_id,
                    "description": m.description,
                    "file_path": m.file_path,
                    "diff_file": diff_name,
                }
            )
        (work / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8", newline="\n")
        (work / "reference.diff").write_text(
            (task_dir / "solution" / "reference.diff").read_text(encoding="utf-8"),
            encoding="utf-8",
            newline="\n",
        )

        runner_script = f'''
import json, subprocess, pathlib, shutil
subprocess.run(["git", "config", "--global", "--add", "safe.directory", "/app"], check=True)
work = pathlib.Path("/work")
app = pathlib.Path("/app")
manifest = json.loads((work / "manifest.json").read_text())
results = []
for item in manifest:
    subprocess.run(["git", "-C", "/app", "checkout", "--", "."], check=True)
    subprocess.run(["git", "-C", "/app", "clean", "-fdx", "--", "src", "tests"], check=True)
    subprocess.run(["git", "-C", "/app", "apply", "--whitespace=nowarn", "/work/reference.diff"], check=True)
    # Overwrite target file with mutated diff? Better: git apply reference.diff FIRST, then mutant diff was diffed against patched!
    # Wait: mutant diff was diffed against patched file, so applying mutant diff after reference.diff transforms patched -> mutated!
    ap = subprocess.run(["git", "-C", "/app", "apply", "--whitespace=nowarn", f"/work/{{item['diff_file']}}"], capture_output=True, text=True)
    if ap.returncode != 0:
        results.append({{"mutant_id": item["mutant_id"], "killed": False, "rc": 99, "note": ap.stderr}})
        continue
    shutil.copy2(f"/work/{test_filename}", f"/app/tests/{test_filename}")
    pt = subprocess.run(
        ["python", "-m", "pytest", "-p", "no:cacheprovider", "-q", "--tb=no", f"tests/{test_filename}"],
        cwd="/app",
        capture_output=True,
        text=True,
    )
    results.append({{
        "mutant_id": item["mutant_id"],
        "killed": pt.returncode != 0,
        "rc": pt.returncode,
    }})
(work / "results.json").write_text(json.dumps(results))
'''
        (work / "run_mutants.py").write_text(runner_script, encoding="utf-8", newline="\n")

        proc = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "-v",
                f"{work.resolve()}:/work",
                image_tag,
                "python",
                "/work/run_mutants.py",
            ],
            capture_output=True,
            text=True,
            timeout=300,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"Docker mutant runner failed (rc={proc.returncode}):\n{proc.stdout}\n{proc.stderr}"
            )
        raw_results = json.loads((work / "results.json").read_text(encoding="utf-8"))

    by_id = {r["mutant_id"]: r for r in raw_results}
    records: list[MutationRecord] = []
    first_survivor: GeneratedMutant | None = None
    for m in mutants:
        res = by_id.get(m.mutant_id, {"killed": False, "rc": 0})
        killed = bool(res["killed"])
        records.append(
            MutationRecord(
                mutant_id=m.mutant_id,
                description=m.description,
                file_path=m.file_path,
                killed=killed,
                reward_on_mutant=0.0 if killed else 1.0,
            )
        )
        if not killed and first_survivor is None:
            first_survivor = m

    return records, first_survivor
