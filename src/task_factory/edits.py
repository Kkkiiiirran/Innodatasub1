"""Structured anchored-edit applicator, AST safety guards, and git diff generator."""

from __future__ import annotations

import ast
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from task_factory.config import CLICK_ALLOWED_TOP_IMPORTS, AnchoredEdit


class EditApplicationError(RuntimeError):
    """Raised when anchored edits fail to apply or violate AST/import guards."""


def _normalize(text: str) -> str:
    return text.replace("\r\n", "\n")


def _decorator_names(node: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    names: set[str] = set()
    for dec in node.decorator_list:
        if isinstance(dec, ast.Name):
            names.add(dec.id)
        elif isinstance(dec, ast.Attribute):
            names.add(dec.attr)
        elif isinstance(dec, ast.Call):
            if isinstance(dec.func, ast.Name):
                names.add(dec.func.id)
            elif isinstance(dec.func, ast.Attribute):
                names.add(dec.func.attr)
    return names


def _top_level_imports(tree: ast.Module) -> set[str]:
    found: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.add(node.module)
    return found


def check_python_ast_guards(
    source: str,
    rel_path: str,
    original_source: str | None = None,
) -> None:
    """Validate syntax, disallow duplicate def/method shadowing, and check Click light imports."""
    try:
        tree = ast.parse(source, filename=rel_path)
    except SyntaxError as exc:
        raise EditApplicationError(f"SyntaxError in {rel_path} at line {exc.lineno}: {exc.msg}") from exc

    # 1. Check module-level non-overload function/class duplicates
    mod_funcs: Counter[str] = Counter()
    mod_classes: Counter[str] = Counter()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            decs = _decorator_names(node)
            if "overload" not in decs:
                mod_funcs[node.name] += 1
        elif isinstance(node, ast.ClassDef):
            mod_classes[node.name] += 1
            meth_counts: Counter[str] = Counter()
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    decs = _decorator_names(child)
                    if "overload" in decs or "setter" in decs or "deleter" in decs:
                        continue
                    meth_counts[child.name] += 1
            dups = [name for name, cnt in meth_counts.items() if cnt > 1]
            if dups:
                raise EditApplicationError(
                    f"Duplicate method definition(s) in {rel_path} class {node.name}: {dups}. "
                    "Use action='replace_block' on the existing method instead of inserting a duplicate."
                )

    dup_funcs = [name for name, cnt in mod_funcs.items() if cnt > 1]
    dup_classes = [name for name, cnt in mod_classes.items() if cnt > 1]
    if dup_funcs or dup_classes:
        raise EditApplicationError(
            f"Duplicate top-level definition(s) in {rel_path}: funcs={dup_funcs}, classes={dup_classes}"
        )

    # 2. Check newly added top-level imports on Click startup modules against test_light_imports
    # (`click.testing` is never imported by `import click` and already imports pdb/tempfile/shlex)
    if rel_path.startswith("src/click/") and rel_path != "src/click/testing.py":
        existing_imports: set[str] = set()
        if original_source is not None:
            try:
                existing_imports = _top_level_imports(ast.parse(original_source, filename=rel_path))
            except SyntaxError:
                existing_imports = set()
        for top in _top_level_imports(tree):
            if top in existing_imports:
                continue
            root = top.split(".")[0]
            if (
                root != "click"
                and top not in CLICK_ALLOWED_TOP_IMPORTS
                and root not in CLICK_ALLOWED_TOP_IMPORTS
            ):
                raise EditApplicationError(
                    f"Top-level `import {top}` in {rel_path} violates Click's test_light_imports. "
                    f"Move `import {top}` inside the function/method body where it is used."
                )


def apply_anchored_edits_to_dict(
    base_files: dict[str, str],
    edits: list[AnchoredEdit],
) -> dict[str, str]:
    """Apply anchored edits in memory and run AST + import safety guards."""
    if not edits:
        raise EditApplicationError("No edits were provided.")

    updated: dict[str, str] = {}
    for edit in edits:
        rel = edit.file_path.replace("\\", "/").lstrip("/")
        if not rel.startswith("src/click/") or not rel.endswith(".py"):
            raise EditApplicationError(
                f"Disallowed edit target {rel!r}: edits must modify Python files under src/click/ only."
            )
        content = updated.get(rel)
        if content is None:
            if rel not in base_files:
                raise EditApplicationError(f"Target file {rel!r} does not exist in Click checkout.")
            content = _normalize(base_files[rel])

        anchor = _normalize(edit.anchor)
        new_code = _normalize(edit.new_code)
        if not anchor.strip():
            raise EditApplicationError(f"Empty anchor in edit for {rel}")

        occurrences = content.count(anchor)
        if occurrences == 0:
            raise EditApplicationError(
                f"Anchor not found in {rel}:\n---\n{anchor[:300]}\n---"
            )
        if occurrences > 1:
            lines = content.splitlines()
            match_hints: list[str] = []
            search_start = 0
            for idx_m in range(min(occurrences, 5)):
                pos = content.find(anchor, search_start)
                if pos == -1:
                    break
                line_no = content[:pos].count("\n") + 1
                lo = max(0, line_no - 3)
                hi = min(len(lines), line_no + 4)
                snippet = "\n".join(f"L{ln}: {lines[ln - 1]}" for ln in range(lo + 1, hi + 1))
                match_hints.append(f"Match {idx_m + 1} at line {line_no}:\n{snippet}")
                search_start = pos + len(anchor)
            raise EditApplicationError(
                f"Anchor appears {occurrences} times in {rel}; provide a longer unique anchor (>=3 lines):\n"
                f"---\n{anchor[:200]}\n---\n" + "\n\n".join(match_hints)
            )

        if edit.action == "replace_block":
            content = content.replace(anchor, new_code, 1)
        elif edit.action == "insert_after":
            idx = content.index(anchor) + len(anchor)
            sep = "" if (anchor.endswith("\n") or new_code.startswith("\n")) else "\n"
            content = content[:idx] + sep + new_code + content[idx:]
        elif edit.action == "insert_before":
            idx = content.index(anchor)
            sep = "" if (new_code.endswith("\n") or anchor.startswith("\n")) else "\n"
            content = content[:idx] + new_code + sep + content[idx:]
        else:
            raise EditApplicationError(f"Unknown edit action: {edit.action}")

        updated[rel] = content

    for rel, src in updated.items():
        check_python_ast_guards(src, rel, original_source=base_files.get(rel))

    return updated


def build_verified_git_diff(
    repo_path: Path,
    edits: list[AnchoredEdit],
) -> str:
    """Apply edits in an isolated temp git checkout, run AST guards, generate git diff, and verify git apply."""
    base_files: dict[str, str] = {}
    for edit in edits:
        rel = edit.file_path.replace("\\", "/").lstrip("/")
        fpath = repo_path / rel
        if fpath.is_file():
            base_files[rel] = fpath.read_text(encoding="utf-8")

    updated = apply_anchored_edits_to_dict(base_files, edits)

    with tempfile.TemporaryDirectory(prefix="tf_diff_") as tmp:
        tmp_path = Path(tmp)
        # Clone locally from the pinned checkout so git diff & git apply --check are 100% real
        subprocess.run(
            ["git", "clone", "--quiet", str(repo_path), str(tmp_path / "repo")],
            check=True,
            capture_output=True,
            text=True,
        )
        work = tmp_path / "repo"
        for rel, new_src in updated.items():
            target = work / rel
            target.write_text(new_src, encoding="utf-8", newline="\n")

        diff_proc = subprocess.run(
            ["git", "-C", str(work), "diff", "--no-color"],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        diff_text = diff_proc.stdout
        if not diff_text.strip():
            raise EditApplicationError("Generated git diff is empty; edits produced no file changes.")

        # Verify diff applies cleanly on untouched repo
        subprocess.run(
            ["git", "-C", str(work), "reset", "--hard", "--quiet"],
            check=True,
            capture_output=True,
            text=True,
        )
        diff_file = tmp_path / "reference.diff"
        diff_file.write_text(diff_text, encoding="utf-8", newline="\n")
        apply_proc = subprocess.run(
            ["git", "-C", str(work), "apply", "--check", str(diff_file)],
            capture_output=True,
            text=True,
        )
        if apply_proc.returncode != 0:
            raise EditApplicationError(f"git apply --check failed: {apply_proc.stderr}")

        # Verify py_compile on every modified file after patch application
        subprocess.run(
            ["git", "-C", str(work), "apply", str(diff_file)],
            check=True,
            capture_output=True,
            text=True,
        )
        for rel in updated:
            py_file = work / rel
            comp = subprocess.run(
                ["python", "-m", "py_compile", str(py_file)],
                capture_output=True,
                text=True,
            )
            if comp.returncode != 0:
                raise EditApplicationError(f"py_compile failed on {rel}: {comp.stderr}")

    return diff_text
