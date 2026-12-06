"""Contract-first dual-path LLM synthesizer (isolated tests vs edits + blind-reader audit)."""

from __future__ import annotations

import ast
from pathlib import Path

from pydantic import BaseModel, Field

from task_factory.config import AnchoredEdit, FeatureContract, SlotSpec
from task_factory.edits import EditApplicationError, build_verified_git_diff
from task_factory.llm import CachedLLMClient
from task_factory.planner import RepoMap


class _InstructionAndTestsPayload(BaseModel):
    instruction_md: str
    test_filename: str
    test_code: str


class _EditsPayload(BaseModel):
    edits: list[AnchoredEdit] = Field(default_factory=list)


class _BlindAuditPayload(BaseModel):
    passed: bool
    missing_details: list[str] = Field(default_factory=list)
    revised_instruction_md: str = ""


def extract_pytest_node_ids(test_filename: str, test_code: str) -> list[str]:
    """Parse generated pytest code with AST to extract exact pytest node IDs."""
    try:
        tree = ast.parse(test_code, filename=test_filename)
    except SyntaxError as exc:
        raise ValueError(f"Generated test file {test_filename} has SyntaxError: {exc}") from exc

    node_ids: list[str] = []
    prefix = f"tests/{test_filename}"
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            node_ids.append(f"{prefix}::{node.name}")
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            for child in node.body:
                if isinstance(child, ast.FunctionDef) and child.name.startswith("test_"):
                    node_ids.append(f"{prefix}::{node.name}::{child.name}")
    if not node_ids:
        raise ValueError(f"No pytest `test_*` functions found in {test_filename}.")
    return node_ids


def _render_file_with_lines(path: Path, max_chars: int = 24000) -> str:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    numbered = [f"{idx:4d} | {line}" for idx, line in enumerate(lines, 1)]
    joined = "\n".join(numbered)
    if len(joined) <= max_chars:
        return joined
    # Keep header + tail if file is huge (like core.py) — still plenty of context
    head = "\n".join(numbered[:350])
    tail = "\n".join(numbered[-250:])
    return f"{head}\n\n... [middle lines omitted for size; exact class anchors follow] ...\n\n{tail}"


_IMPORTANT_CLASS_METHODS: dict[str, set[str]] = {
    "Parameter": {
        "__init__",
        "to_info_dict",
        "type_cast_value",
        "process_value",
        "full_process_value",
        "handle_parse_result",
        "get_default",
        "consume_value",
        "shell_complete",
    },
    "Option": {
        "__init__",
        "_validate",
        "to_info_dict",
        "get_default",
        "get_error_hint",
        "add_to_parser",
        "get_help_spec",
        "get_help_record",
        "get_help_extra",
        "consume_value",
        "process_value",
        "full_process_value",
        "handle_parse_result",
        "prompt_for_value",
        "shell_complete",
    },
    "Command": {
        "__init__",
        "to_info_dict",
        "get_usage",
        "get_params",
        "format_usage",
        "collect_usage_pieces",
        "get_help",
        "format_help",
        "format_help_text",
        "format_options",
        "format_arguments",
        "format_epilog",
        "make_context",
        "parse_args",
        "invoke",
        "main",
        "shell_complete",
    },
    "Group": {
        "__init__",
        "to_info_dict",
        "add_command",
        "get_command",
        "list_commands",
        "format_options",
        "format_commands",
        "parse_args",
        "invoke",
        "resolve_command",
        "shell_complete",
    },
    "Context": {
        "__init__",
        "to_info_dict",
        "invoke",
        "forward",
        "lookup_default",
        "call_on_close",
        "close",
        "exit",
    },
}


def _extract_class_snippets(
    repo_path: Path,
    rel_paths: list[str],
    target_classes: list[str],
    max_class_lines: int = 120,
    max_total_chars: int = 8200,
    focus_hint: str = "",
) -> str:
    """Extract exact verbatim source of target classes, prioritizing focused classes within prompt budget."""
    hint_low = focus_hint.lower()
    chunks: list[str] = []
    per_file_budget = max(2500, max_total_chars // max(1, len(rel_paths)))

    for rel in rel_paths:
        fpath = repo_path / rel
        if not fpath.is_file():
            continue
        source = fpath.read_text(encoding="utf-8")
        lines = source.splitlines()
        tree = ast.parse(source, filename=rel)

        class_nodes: list[ast.ClassDef] = [
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and (not target_classes or node.name in target_classes)
        ]

        if not class_nodes:
            chunks.append(f"=== {rel} ===\n" + _render_file_with_lines(fpath, max_chars=per_file_budget))
            continue

        if hint_low and len(class_nodes) > 1:
            mentioned = [c for c in class_nodes if c.name.lower() in hint_low]
            others = [c for c in class_nodes if c.name.lower() not in hint_low]
            if mentioned:
                class_nodes = mentioned + others[:1]

        file_parts = [f"=== {rel} ==="]
        header_end = min(35, len(lines))
        file_parts.append(f"-- section: module header (L1-L{header_end}) --")
        file_parts.extend(lines[:header_end])

        for cls in class_nodes:
            cls_start = cls.lineno
            cls_end = cls.end_lineno or cls.lineno
            cls_len = cls_end - cls_start + 1
            file_parts.append(f"-- section: class {cls.name} (L{cls_start}-L{cls_end}) --")

            is_secondary = bool(hint_low and len(class_nodes) > 1 and cls.name.lower() not in hint_low)
            if is_secondary and cls_len > 45:
                file_parts.extend(lines[cls_start - 1 : min(cls_end, cls_start + 28)])
                file_parts.append(f"    # ... [omitted remainder of secondary class {cls.name}] ...")
                continue

            if cls_len <= max_class_lines or cls.name not in _IMPORTANT_CLASS_METHODS:
                file_parts.extend(lines[cls_start - 1 : min(cls_end, cls_start + max_class_lines + 40)])
                continue

            # Keep class `def`/signature line + non-docstring class-body attributes, skip giant Sphinx class docstring
            keep_names = _IMPORTANT_CLASS_METHODS[cls.name]
            methods = [
                n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            first_method_line = methods[0].lineno if methods else cls_end + 1
            doc_range: tuple[int, int] | None = None
            if (
                cls.body
                and isinstance(cls.body[0], ast.Expr)
                and isinstance(cls.body[0].value, ast.Constant)
                and isinstance(cls.body[0].value.value, str)
            ):
                dnode = cls.body[0]
                if (dnode.end_lineno or dnode.lineno) - dnode.lineno >= 4:
                    doc_range = (dnode.lineno, dnode.end_lineno or dnode.lineno)

            for ln in range(cls_start, first_method_line):
                if doc_range and doc_range[0] <= ln <= doc_range[1]:
                    if ln == doc_range[0]:
                        file_parts.append(f"    # ... [omitted class {cls.name} docstring L{doc_range[0]}-L{doc_range[1]}] ...")
                    continue
                file_parts.append(lines[ln - 1])

            for m in methods:
                m_start = m.lineno
                m_end = m.end_lineno or m.lineno
                if m.decorator_list:
                    m_start = min(m_start, m.decorator_list[0].lineno)
                if m.name in keep_names:
                    mdoc_range: tuple[int, int] | None = None
                    if (
                        m.body
                        and isinstance(m.body[0], ast.Expr)
                        and isinstance(m.body[0].value, ast.Constant)
                        and isinstance(m.body[0].value.value, str)
                    ):
                        md = m.body[0]
                        if (md.end_lineno or md.lineno) - md.lineno >= 6:
                            mdoc_range = (md.lineno, md.end_lineno or md.lineno)
                    for ln in range(m_start, m_end + 1):
                        if mdoc_range and mdoc_range[0] <= ln <= mdoc_range[1]:
                            if ln == mdoc_range[0]:
                                file_parts.append(f"        # ... [omitted docstring L{mdoc_range[0]}-L{mdoc_range[1]}] ...")
                            continue
                        file_parts.append(lines[ln - 1])
                else:
                    file_parts.append(f"    # ... [omitted method {cls.name}.{m.name} L{m_start}-L{m_end}] ...")

        tail_start = max(header_end + 1, len(lines) - 24)
        tail_block = ""
        if tail_start <= len(lines):
            tail_block = f"\n-- section: module tail (L{tail_start}-L{len(lines)}) --\n" + "\n".join(
                lines[tail_start - 1 :]
            )

        body_str = "\n".join(file_parts)
        keep_body_cap = max(1200, per_file_budget - len(tail_block) - 40)
        if len(body_str) > keep_body_cap:
            body_str = body_str[:keep_body_cap] + "\n... [truncated middle]"
        chunks.append(body_str + tail_block)

    combined = "\n\n".join(chunks)
    if len(combined) > max_total_chars:
        return combined[:max_total_chars] + "\n... [truncated to stay within prompt budget]"
    return combined


def propose_feature_contract(
    llm: CachedLLMClient,
    repo_map: RepoMap,
    slot: SlotSpec,
    prior_contracts: list[FeatureContract],
) -> FeatureContract:
    """Propose a concrete, multi-rule, non-overlapping new feature and Interface Contract for one slot."""
    seam_digest = repo_map.format_seam_digest(slot.target_files)
    prior_summary = (
        "\n".join(
            f"- {c.slug} ({c.slot_id} / {c.behavior_shape}): {c.title} | symbols={c.public_symbols} | files={c.target_files}"
            for c in prior_contracts
        )
        or "None yet."
    )

    system_prompt = (
        "You are a principal Python library architect designing challenging, realistic benchmark "
        "feature-development tasks for `pallets/click` v8.5.1. You design REALISTIC NEW FEATURES "
        "(never bug fixes, never trivial single-flag wrappers) that fit Click's idiomatic architecture "
        "and do NOT already exist in Click 8.5.1. Return ONLY valid JSON matching the FeatureContract schema."
    )

    user_prompt = f"""
Design ONE brand-new, challenging feature task for slot `{slot.slot_id}`:
- Subsystem / Archetype: {slot.archetype}
- Behavior Shape (reasoning dimension): {slot.behavior_shape or slot.archetype}
- Allowed target files: {slot.target_files}
- Target classes/seams: {slot.target_classes}
- Slot description: {slot.description}
- Orthogonality constraints: {slot.variation_constraints}

Already planned tasks (DO NOT overlap in behavior, symbol names, or API surface):
{prior_summary}

Click 8.5.1 AST & PageRank seam map:
{seam_digest}

Strict engineering & difficulty rules:
1. Must be a NEW feature, NOT a bug fix. Do NOT propose a trivial single-boolean flag or one-line wrapper; design a feature with 6 to 9 concrete numbered behavioral rules.
2. At least 2 of those rules MUST govern non-trivial interactions or precedence with existing Click mechanisms (e.g., `envvar`, `default_map`, `multiple`, `nargs`, `count`, `prompt`, `show_default`, `ParameterSource`, `chain` groups, `resilient_parsing`, `--help`, or shell completion).
3. Ideally span 2 integration points (methods or classes) within {slot.target_files} (optionally re-exporting public symbols in `src/click/__init__.py` if needed).
4. Do NOT duplicate or collide with any existing Click symbol (`DateTime`, `IntRange`, `FloatRange`, `Choice`, `UUID`, `Tuple`, `UNSET`, etc.).
5. Never require network access, external dependencies, or new top-level stdlib imports outside Click's light-imports allowlist (put `json`/`re` etc. imports lazily inside methods if needed).
6. Specify exact public API, parameter names, types, defaults, precedence rules, exact exception classes (`click.BadParameter`, `click.UsageError`, `ValueError`, `TypeError`), and documented error substrings so an engineer reading ONLY `instruction.md` can implement every rule unambiguously.
7. `slug` must be short kebab-case (e.g., `click-duration-param-type`, `click-option-conditional-rules`).
8. `target_files` must be a non-empty subset of {slot.target_files} (optionally plus `"src/click/__init__.py"`).

Return JSON matching:
{{
  "slug": "...",
  "title": "...",
  "slot_id": "{slot.slot_id}",
  "archetype": "{slot.archetype}",
  "behavior_shape": "{slot.behavior_shape}",
  "target_files": ["..."],
  "public_symbols": ["..."],
  "signature_summary": "Exact Python signature(s) and parameter defaults",
  "observable_behavior": ["Rule 1: ...", "Rule 2: ...", "... (6 to 9 concrete rules including >=2 cross-feature interactions)"],
  "edge_cases_and_errors": ["Rule E1: Invalid input raises click.BadParameter with message containing ...", "..."],
  "non_regression_notes": "Why existing 2400+ Click tests stay unaffected when feature args are unused",
  "why_new_feature_not_bugfix": "..."
}}
"""
    contract = llm.complete_model(
        schema=FeatureContract,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        tag=f"contract_{slot.slot_id}",
        role="generator",
    )
    contract.slot_id = slot.slot_id
    contract.archetype = slot.archetype
    if not contract.behavior_shape:
        contract.behavior_shape = slot.behavior_shape
    return contract


def synthesize_instruction_and_tests(
    llm: CachedLLMClient,
    contract: FeatureContract,
) -> tuple[str, str, str, list[str]]:
    """Path A (isolated from solution): generate instruction.md and standalone pytest suite."""
    system_prompt = (
        "You are writing a benchmark problem specification (`instruction.md`) and an independent "
        "hidden verification pytest suite for `pallets/click` 8.5.1. "
        "CRITICAL ISOLATION RULE: You have NOT seen any reference patch. "
        "FAIRNESS RULE: Every error message substring, behavior rule, parameter/method name, and exit code "
        "asserted in `test_code` MUST be explicitly stated in `instruction_md`. "
        "HYGIENE RULE: Never mention tests, reference solutions, diffs, or AI generation in `instruction_md`. "
        "Return ONLY valid JSON."
    )

    user_prompt = f"""
Feature Contract:
{contract.model_dump_json(indent=2)}

Produce:
1. `instruction_md`: Clear, declarative markdown specification for the coding agent.
   - Include exact module path(s), exact symbol names, keyword-only vs positional parameter conventions, types, defaults, and exact exception types/substrings.
   - State every numbered rule (including all cross-feature precedence/interaction rules) explicitly.
   - Include concrete usage examples and expected behavior.
   - Do NOT include internal implementation code, patch diffs, or any mention of test files / reference solutions.
2. `test_filename`: Must match `test_<underscored_slug>.py` (e.g., `test_duration_param_type.py`).
3. `test_code`: Complete standalone `pytest` file using `import click` / `from click.testing import CliRunner` / `import pytest`.
   - Write 8 to 14 crisp, deterministic unit & CLI tests covering happy paths, multi-rule interactions (precedence with envvars/defaults/multiple/help), boundary conditions, and error cases.
   - CRITICAL: EVERY single `test_*` function MUST exercise the new feature so that EVERY test FAILS on unmodified Click 8.5.1 (`nop == 0.0`).
   - Click 8.5.1 invariants:
     * `click.UsageError` and `click.BadParameter` exit with `exit_code == 2` in `CliRunner().invoke(...)` (NOT `1`).
     * `@click.command()` automatically adds `--help` under `"Options:"` unless `add_help_option=False` is passed.
     * Click's pytest runs with `filterwarnings = ["error"]` — never call deprecated helpers like `click.get_binary_stream(...)` in tests (use `sys.stdout.buffer` or `click.echo`).
     * `ParamType.__init__` does NOT accept `multiple=...` or `nargs=...`; pass `multiple=True` or `nargs=...` on `@click.option(...)` / `click.Option(...)`, NEVER to `MyParamType(...)`.
     * For `multiple=True` options, `default_map` MUST provide a `list` or `tuple` (e.g. `default_map={{"size": ["1KB", "2KB"]}}`), NEVER a single string (`"1KB 2KB"`), because Click raises `'Value must be an iterable.'` (`exit_code == 2`).
     * `multiple=True` options always pass a Python **`tuple`** to the command callback (`str(size)` renders `"(1000, 2000)"`, NEVER `"[1000, 2000]"`).
     * Standard `multiple=True` envvars split on whitespace (e.g. `"a b c"`), unless a custom `ParamType.envvar_list_splitter` is explicitly specified by the feature.
     * On every `assert result.exit_code == ...` check, write `assert result.exit_code == 0, result.output` so diagnostics show CLI errors immediately.
   - Every substring asserted in `assert "..." in ...` or `pytest.raises(..., match=...)` MUST be explicitly documented in `instruction_md`!
   - Do NOT modify global state without cleanup, and do NOT access network or filesystem outside `tmp_path` / `CliRunner.isolated_filesystem()`.
   - Import ONLY standard library + `pytest` + `click`.

Return JSON:
{{
  "instruction_md": "# ...",
  "test_filename": "test_...",
  "test_code": "import pytest\\nimport click\\n..."
}}
"""
    payload = llm.complete_model(
        schema=_InstructionAndTestsPayload,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        tag=f"tests_{contract.slug}",
        role="generator",
    )
    fname = Path(payload.test_filename).name
    if not fname.startswith("test_") or not fname.endswith(".py"):
        fname = f"test_{contract.slug.replace('-', '_')}.py"
    node_ids = extract_pytest_node_ids(fname, payload.test_code)
    return payload.instruction_md, fname, payload.test_code, node_ids


def synthesize_solution_edits(
    llm: CachedLLMClient,
    repo_path: Path,
    contract: FeatureContract,
    instruction_md: str,
    slot: SlotSpec,
    max_edit_retries: int = 2,
    tag_prefix: str = "",
) -> tuple[list[AnchoredEdit], str]:
    """Path B (isolated from tests): generate structured anchored edits and verify git diff."""
    export_files = list(dict.fromkeys(list(contract.target_files) + ["src/click/__init__.py"]))
    source_context = _extract_class_snippets(
        repo_path,
        export_files,
        slot.target_classes,
        max_class_lines=100,
        max_total_chars=8000,
        focus_hint=f"{contract.title}\n{contract.signature_summary}\n{instruction_md[:1800]}",
    )

    system_prompt = (
        "You are a senior Python maintainer implementing a new feature in `pallets/click` 8.5.1. "
        "You will NOT generate unified diffs (diff line numbers break). Instead, you return a JSON list of "
        "exact anchored edits (`replace_block`, `insert_after`, `insert_before`) against the provided source lines. "
        "CRITICAL RULES:\n"
        "- Every `anchor` string MUST be copied VERBATIM (exact indentation & characters) from real Python code in the provided file and MUST be unique in that file.\n"
        "- Make every `anchor` at least 3-5 consecutive lines long (e.g. include the enclosing `def ...` or adjacent lines) so it never collides across classes like Parameter vs Option.\n"
        "- NEVER use `# ... [omitted ...]` placeholder comments as an anchor or in `new_code`.\n"
        "- NEVER add duplicate methods (e.g. a second `__init__` or `convert`); use `replace_block` on the existing method/region when modifying an existing method.\n"
        "- NEVER add new top-level stdlib imports (like `import json`, `import math`, `import dataclasses`) or `CompletionItem` imports at module top level; put any needed imports inside the function/method body (e.g. `from click.shell_completion import CompletionItem` inside `shell_complete`).\n"
        "- EXPORTS: every NEW public class/function that tests reach as `click.<Name>` (e.g. `click.SizeParamType`) MUST also be re-exported in `src/click/__init__.py` with ONE `insert_after` edit adding `from .types import <Name> as <Name>` after the existing `from .types import UUID as UUID` line; a class defined only in `types.py` is not visible to `click.<Name>` and fails tests with `AttributeError`. Click 8.5.1 has NO `__all__` list, so never anchor on or add `__all__`.\n"
        "- Match EVERY documented parameter name, default, exception type, and exact error message substring from `instruction.md` verbatim.\n"
        "- When implementing a `ParamType`, keep `Option(multiple=True)` working via Click's standard `type_cast_value` (handle both scalar `value` and sequence `value` safely if needed).\n"
        "- Preserve 100% backward compatibility with existing Click tests when the new feature is not enabled.\n"
        "Return ONLY valid JSON."
    )

    base_user_prompt = f"""
Target: {contract.slug} | Files: {contract.target_files} | Symbols: {contract.public_symbols}
Signature: {contract.signature_summary}

Instruction Specification:
{instruction_md[:3200]}

Current Source Code from pinned `pallets/click` 8.5.1:
{source_context}

Return JSON matching:
{{
  "edits": [
    {{
      "file_path": "src/click/...",
      "action": "replace_block" | "insert_after" | "insert_before",
      "anchor": "exact verbatim code snippet from the file",
      "new_code": "exact replacement or inserted Python code with matching indentation"
    }}
  ]
}}
"""
    last_error = ""
    prompt = base_user_prompt
    for attempt in range(max_edit_retries + 1):
        payload = llm.complete_model(
            schema=_EditsPayload,
            system_prompt=system_prompt,
            user_prompt=prompt,
            tag=f"{tag_prefix}edits_{contract.slug}_try{attempt}",
            role="generator",
        )
        try:
            diff_text = build_verified_git_diff(repo_path, payload.edits)
            return payload.edits, diff_text
        except EditApplicationError as exc:
            last_error = str(exc)
            # Find the closest actual verbatim slice in the target file if anchor missed
            hint_lines: list[str] = []
            for ed in payload.edits:
                fpath = repo_path / ed.file_path
                if fpath.is_file():
                    file_lines = fpath.read_text(encoding="utf-8").splitlines()
                    first_anchor_line = next((ln.strip() for ln in ed.anchor.splitlines() if ln.strip()), "")
                    if first_anchor_line:
                        matches_found = 0
                        for idx, fl in enumerate(file_lines):
                            if first_anchor_line[:24] in fl:
                                lo = max(0, idx - 2)
                                hi = min(len(file_lines), idx + 28)
                                hint_lines.append(
                                    f"Verbatim lines in {ed.file_path} around L{idx + 1}:\n"
                                    + "\n".join(file_lines[lo:hi])
                                )
                                matches_found += 1
                                if matches_found >= 3:
                                    break
            hint_block = "\n\n".join(hint_lines[:2])
            prompt = (
                f"{base_user_prompt}\n\n"
                f"PREVIOUS EDIT ATTEMPT FAILED WITH:\n{last_error}\n\n"
                + (f"EXACT VERBATIM FILE SLICE FOR ANCHORING:\n{hint_block}\n\n" if hint_block else "")
                + "Copy anchors CHARACTER-FOR-CHARACTER from the source above and return corrected JSON."
            )

    raise EditApplicationError(
        f"Failed to produce clean edits for {contract.slug} after {max_edit_retries + 1} attempts: {last_error}"
    )


def audit_blind_reader(
    llm: CachedLLMClient,
    instruction_md: str,
    test_code: str,
    slug: str,
) -> tuple[bool, str, str]:
    """Verify instruction.md completely specifies every tested behavior without ambiguity."""
    system_prompt = (
        "You are a strict benchmark reviewer performing a blind-reader completeness audit. "
        "Compare `instruction.md` against the hidden pytest suite. If every assertion, parameter name, "
        "default, return value, and error type in the tests is clearly specified in `instruction.md`, "
        "set `passed = true`. Otherwise set `passed = false`, list what is missing, and provide a "
        "complete `revised_instruction_md` that adds the missing API contract details WITHOUT leaking test code. "
        "Return ONLY valid JSON."
    )
    user_prompt = f"""
=== instruction.md ===
{instruction_md}

=== hidden test suite ===
{test_code}

Return JSON:
{{
  "passed": true/false,
  "missing_details": ["..."],
  "revised_instruction_md": "..."
}}
"""
    audit = llm.complete_model(
        schema=_BlindAuditPayload,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        tag=f"blind_audit_{slug}",
        role="generator",
    )
    final_instruction = instruction_md
    if not audit.passed and audit.revised_instruction_md.strip():
        final_instruction = audit.revised_instruction_md.strip() + "\n"
    notes = "; ".join(audit.missing_details) if audit.missing_details else "OK"
    return audit.passed, notes, final_instruction


def _extract_edit_windows(
    repo_path: Path,
    edits: list[AnchoredEdit],
    pad_lines: int = 18,
    max_chars: int = 5500,
) -> str:
    """Extract compact verbatim windows around each anchored edit for fast, low-token repair calls."""
    by_file: dict[str, list[tuple[int, int]]] = {}
    for ed in edits:
        fpath = repo_path / ed.file_path
        if not fpath.is_file():
            continue
        text = fpath.read_text(encoding="utf-8")
        lines = text.splitlines()
        idx = text.find(ed.anchor)
        if idx >= 0:
            start_ln = text[:idx].count("\n") + 1
            end_ln = start_ln + ed.anchor.count("\n")
            lo = max(1, start_ln - pad_lines)
            hi = min(len(lines), end_ln + pad_lines)
        else:
            lo, hi = 1, min(len(lines), 60)
        by_file.setdefault(ed.file_path, []).append((lo, hi))

    chunks: list[str] = []
    for rel, ranges in by_file.items():
        lines = (repo_path / rel).read_text(encoding="utf-8").splitlines()
        merged: list[list[int]] = []
        for lo, hi in sorted(ranges):
            if merged and lo <= merged[-1][1] + 5:
                merged[-1][1] = max(merged[-1][1], hi)
            else:
                merged.append([lo, hi])
        parts = [f"=== {rel} ==="]
        for lo, hi in merged:
            parts.append(f"-- lines L{lo}-L{hi} --")
            parts.extend(lines[lo - 1 : hi])
        chunks.append("\n".join(parts))

    joined = "\n\n".join(chunks)
    return joined[:max_chars]


def repair_solution_from_failure(
    llm: CachedLLMClient,
    repo_path: Path,
    contract: FeatureContract,
    instruction_md: str,
    slot: SlotSpec,
    previous_edits: list[AnchoredEdit],
    pytest_failure_excerpt: str,
    attempt: int,
) -> tuple[list[AnchoredEdit], str]:
    """Targeted patch repair fed by real Docker pytest output (without leaking full test file)."""
    compact_context = _extract_edit_windows(repo_path, previous_edits)
    if not compact_context.strip():
        compact_context = _extract_class_snippets(
            repo_path,
            list(dict.fromkeys(list(contract.target_files) + ["src/click/__init__.py"])),
            slot.target_classes,
        )[:6500]

    system_prompt = (
        "You are repairing a failing implementation patch for `pallets/click` 8.5.1 based on Docker pytest "
        "failure logs. Fix the root cause cleanly while keeping all existing Click regressions green and obeying "
        "Click's light-import rules. Never shadow built-in `type()` when a parameter is named `type` (use `val.__class__.__name__`, NEVER `builtins.type` unless `import builtins` is present). "
        "If `shell_complete` raises `NameError: name 'CompletionItem' is not defined`, import `from click.shell_completion import CompletionItem` INSIDE the `shell_complete` method body. "
        "If pytest reports `AttributeError: <Name>` for `click.<Name>`, the new class is not exported: add ONE `insert_after` edit in `src/click/__init__.py` adding `from .<module> import <Name> as <Name>` after a verbatim existing import line. Click 8.5.1 has NO `__all__` list, so never anchor on or add `__all__`. "
        "When pytest failure assertions clarify exact behavior (e.g. Option display name `--tag`/`--verbose` vs `self.name`, "
        "or keeping `count=True` behavior intact instead of converting `count` to `multiple`), satisfy the pytest failure logs accurately. "
        "Return the COMPLETE updated list of anchored edits against the ORIGINAL Click 8.5.1 files below. "
        "Return ONLY valid JSON matching the edits schema."
    )
    base_prompt = f"""
Instruction Summary:
{instruction_md[:1800]}

Previous Anchored Edits (against original Click 8.5.1):
{[e.model_dump() for e in previous_edits]}

Docker Pytest Failure Output:
{pytest_failure_excerpt[:3600]}

Original Click 8.5.1 Source Windows (anchors MUST match verbatim from original files):
{compact_context}

Return corrected COMPLETE edits JSON:
{{"edits": [{{"file_path": "...", "action": "replace_block|insert_after|insert_before", "anchor": "...", "new_code": "..."}}]}}
"""
    prompt = base_prompt
    last_error = ""
    for retry in range(2):
        payload = llm.complete_model(
            schema=_EditsPayload,
            system_prompt=system_prompt,
            user_prompt=prompt,
            tag=f"repair_solution_{contract.slug}_try{attempt}_r{retry}",
            role="generator",
        )
        try:
            diff_text = build_verified_git_diff(repo_path, payload.edits)
            return payload.edits, diff_text
        except EditApplicationError as exc:
            last_error = str(exc)
            prompt = (
                f"Previous edits failed with: {last_error}\n"
                "Re-output valid COMPLETE edits JSON using ONLY verbatim anchors from:\n"
                f"{compact_context}\n\nPrevious attempt edits:\n{[e.model_dump() for e in payload.edits]}"
            )
    raise EditApplicationError(last_error)


def repair_tests_on_nop_leak(
    llm: CachedLLMClient,
    contract: FeatureContract,
    instruction_md: str,
    test_filename: str,
    current_test_code: str,
    baseline_passing_node_ids: list[str],
    attempt: int,
) -> tuple[str, list[str]]:
    """Isolated test-only repair when some tests in fail_to_pass already pass on unmodified Click."""
    system_prompt = (
        "You are fixing a benchmark pytest suite (`nop` leak repair) WITHOUT seeing any solution patch. "
        "Some tests in this file passed on unmodified `pallets/click` 8.5.1 because they did not actually "
        "exercise the new feature. Remove or tighten ONLY those baseline-passing tests so EVERY test in the "
        "file genuinely exercises the documented new feature and FAILS on unmodified Click 8.5.1, while keeping "
        "at least 5 comprehensive feature tests. Return ONLY valid JSON."
    )
    user_prompt = f"""
Instruction Specification:
{instruction_md}

Tests that unexpectedly PASSED on unmodified Click 8.5.1 (`nop`):
{baseline_passing_node_ids}

Current Test File (`{test_filename}`):
{current_test_code}

Return JSON with the cleaned/tightened pytest file (and unchanged `instruction_md`):
{{
  "instruction_md": "(unchanged)",
  "test_filename": "{test_filename}",
  "test_code": "updated full pytest file"
}}
"""
    payload = llm.complete_model(
        schema=_InstructionAndTestsPayload,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        tag=f"repair_nop_leak_{contract.slug}_try{attempt}",
        role="generator",
    )
    node_ids = extract_pytest_node_ids(test_filename, payload.test_code)
    return payload.test_code, node_ids


def repair_tests_from_oracle_defect(
    llm: CachedLLMClient,
    contract: FeatureContract,
    instruction_md: str,
    test_filename: str,
    current_test_code: str,
    pytest_failure_excerpt: str,
    attempt: int,
) -> tuple[str, str, list[str]]:
    """Isolated test+instruction repair when all 2434 Click regressions pass and a test violates Click invariants."""
    system_prompt = (
        "You are fixing a test-author defect in a benchmark pytest suite WITHOUT seeing any solution patch. "
        "All 2,434 baseline Click regression tests passed, and the remaining failure(s) come from a Click 8.5.1 "
        "framework invariant or specification bug inside the test file (or contradictory statement in `instruction_md`): "
        "for example: `click.UsageError` / `BadParameter` exits with `exit_code == 2` (NOT `1`); "
        "`@click.command()` automatically injects `--help` under `'Options:'` unless `add_help_option=False` is passed; "
        "`click.get_binary_stream` is deprecated in Click 8.5 under `filterwarnings=['error']` so tests should use `sys.stdout.buffer` or `click.echo`; "
        "Click's standard `multiple=True` envvar splitter splits on whitespace (e.g. `'one two three'`) unless the feature sets `envvar_list_splitter`; "
        "`ParamType.__init__` does NOT take `multiple=...` (`multiple=True` goes on `@click.option` / `click.Option`); "
        "for `multiple=True` options, `default_map` MUST be a `list` or `tuple` (e.g. `['1KB', '2KB']`), NEVER a string (`'1KB 2KB'` causes Click to raise `'Value must be an iterable.'` with `exit_code == 2`), AND `multiple=True` callbacks receive a Python `tuple` (`'(1000, 2000)'`, not a `list`); "
        "and `count=True` options produce an `int` count rather than a tuple. "
        "Fix ONLY the faulty test expectation/setup in `test_code` (and align `instruction_md` ONLY if it stated the same wrong invariant). "
        "NEVER weaken feature assertions, NEVER make tests pass on unmodified Click (`nop` must stay 0.0), and NEVER rewrite a test to expect `NameError` or an implementation bug in Click. "
        "Return ONLY valid JSON."
    )
    user_prompt = f"""
Instruction Specification:
{instruction_md}

Current Test File (`{test_filename}`):
{current_test_code}

Docker Oracle Failure Log (all 2,434 baseline Click tests PASSED):
{pytest_failure_excerpt[:4500]}

Return JSON:
{{
  "instruction_md": "unchanged or corrected instruction_md markdown",
  "test_filename": "{test_filename}",
  "test_code": "corrected full pytest file"
}}
"""
    payload = llm.complete_model(
        schema=_InstructionAndTestsPayload,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        tag=f"repair_test_defect_{contract.slug}_try{attempt}",
        role="generator",
    )
    node_ids = extract_pytest_node_ids(test_filename, payload.test_code)
    final_instr = payload.instruction_md.strip() + "\n" if payload.instruction_md.strip() else instruction_md
    return final_instr, payload.test_code, node_ids


def strengthen_tests_with_mutant(
    llm: CachedLLMClient,
    contract: FeatureContract,
    instruction_md: str,
    test_filename: str,
    current_test_code: str,
    surviving_mutant_desc: str,
    surviving_mutant_diff: str,
    attempt: int,
) -> tuple[str, list[str]]:
    """Counter-example test strengthening: add targeted test(s) that kill a surviving mutant."""
    system_prompt = (
        "You are strengthening a pytest suite after mutation testing revealed a gap. "
        "A deliberately broken implementation mutant survived all existing tests. "
        "Add 1-2 new pytest tests (preserving all valid existing tests) that assert the correct documented "
        "behavior from `instruction.md` so this broken mutant is guaranteed to fail. "
        "Return ONLY valid JSON."
    )
    user_prompt = f"""
Instruction Specification:
{instruction_md}

Current Test File (`{test_filename}`):
{current_test_code}

Surviving Mutant ({surviving_mutant_desc}):
```diff
{surviving_mutant_diff[:3000]}
```

Return JSON:
{{
  "instruction_md": "(unchanged or clarified if needed)",
  "test_filename": "{test_filename}",
  "test_code": "updated full pytest file"
}}
"""
    payload = llm.complete_model(
        schema=_InstructionAndTestsPayload,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        tag=f"strengthen_{contract.slug}_try{attempt}",
        role="generator",
    )
    node_ids = extract_pytest_node_ids(test_filename, payload.test_code)
    return payload.test_code, node_ids


class _DeepenSpecAndTestsPayload(BaseModel):
    contract: FeatureContract
    instruction_md: str
    test_code: str


def repair_for_fairness(
    llm: CachedLLMClient,
    contract: FeatureContract,
    instruction_md: str,
    test_filename: str,
    test_code: str,
    unstated_words: list[str],
    attempt: int,
) -> tuple[str, str, list[str]]:
    """Align instruction_md and test_code so every asserted token/kwarg is explicitly documented."""
    system_prompt = (
        "You are enforcing strict benchmark fairness WITHOUT seeing any reference patch. "
        "A lexical fairness gate found asserted error words or Click keyword arguments in `test_code` "
        "that are NOT explicitly documented in `instruction_md`. "
        "Fix this cleanly: document exact public keyword names, exception classes, and required error message "
        "substrings in `instruction_md` (declarative spec only, never paste test code or AI tells), OR adjust "
        "overly specific wording assertions in `test_code` if they aren't essential. "
        "Preserve all feature coverage and keep every test failing on unmodified Click 8.5.1. "
        "Return ONLY valid JSON."
    )
    user_prompt = f"""
Unstated asserted words / kwargs flagged by mechanical fairness gate:
{unstated_words}

Current `instruction.md`:
{instruction_md}

Current `{test_filename}`:
{test_code}

Return JSON:
{{
  "instruction_md": "updated declarative instruction.md specifying all tested kwargs and substrings",
  "test_filename": "{test_filename}",
  "test_code": "unchanged or cleaned pytest file"
}}
"""
    payload = llm.complete_model(
        schema=_InstructionAndTestsPayload,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        tag=f"repair_fairness_{contract.slug}_try{attempt}",
        role="generator",
    )
    node_ids = extract_pytest_node_ids(test_filename, payload.test_code)
    final_instr = payload.instruction_md.strip() + "\n" if payload.instruction_md.strip() else instruction_md
    return final_instr, payload.test_code, node_ids


def deepen_task(
    llm: CachedLLMClient,
    repo_path: Path,
    slot: SlotSpec,
    contract: FeatureContract,
    instruction_md: str,
    test_filename: str,
    test_code: str,
    juror_solved_count: int,
    juror_k: int,
    juror_failed_tests: list[str],
    juror_patch_excerpt: str,
    mechanism: str,
    round_idx: int,
) -> tuple[FeatureContract, str, str, list[str], list[AnchoredEdit], str]:
    """Deepen a task that the weak juror solved too easily, preserving Path A / Path B isolation."""
    system_prompt = (
        "You are a principal benchmark architect hardening an AI coding task because a weak solver model "
        f"solved it too easily ({juror_solved_count}/{juror_k} one-shot attempts passed). "
        "You MUST deepen the specification and feature tests using ONLY public Click APIs, keeping the same "
        "core slug and subsystem while turning it into a harder, realistic multi-rule engineering problem. "
        "CRITICAL RULES:\n"
        "- Keep the specification 100% fair and declarative: every rule, precedence order, keyword argument, "
        "and asserted error substring MUST be stated explicitly in `instruction_md`.\n"
        "- Never rely on hidden tricks or unstated phrasing; difficulty must come from multiple interacting rules "
        "(8 to 12 rules) that interact with existing Click features (`envvar`, `default_map`, `multiple`/`nargs`, "
        "`count`, `ParameterSource`, `chain`, `resilient_parsing`, `--help`, re-entrant callbacks, or exception ordering).\n"
        "- Require tests that test combinations of 2+ rules interacting simultaneously.\n"
        "- Keep `contract.slug` identical (`" + contract.slug + "`) and `target_files` within slot limits.\n"
        "Return ONLY valid JSON."
    )
    user_prompt = f"""
Current Task: {contract.slug} ({slot.archetype} x {slot.behavior_shape})
Weak Juror Result: solved {juror_solved_count}/{juror_k} one-shot attempts!
Tests that occasionally tripped the juror: {juror_failed_tests or 'None (solved everything)'}
Required Deepening Mechanism for Round {round_idx}: {mechanism}

Excerpt of what the weak juror wrote so easily:
```diff
{juror_patch_excerpt[:1400]}
```

Current Contract Summary:
slug={contract.slug} | shape={contract.behavior_shape} | files={contract.target_files} | symbols={contract.public_symbols}
signature={contract.signature_summary}

Current `instruction.md`:
{instruction_md[:3200]}

Current `{test_filename}`:
{test_code[:4800]}

Return JSON with deepened `contract`, deepened declarative `instruction_md`, and deepened `test_code` (10 to 16 comprehensive tests where EVERY test fails on unmodified Click 8.5.1):
{{
  "contract": {{ ... }},
  "instruction_md": "# ...",
  "test_code": "import pytest\\nimport click\\n..."
}}
"""
    deep_payload = llm.complete_model(
        schema=_DeepenSpecAndTestsPayload,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        tag=f"deepen_{contract.slug}_r{round_idx}",
        role="generator",
    )
    new_contract = deep_payload.contract
    new_contract.slug = contract.slug
    new_contract.slot_id = slot.slot_id
    new_contract.archetype = slot.archetype
    if not new_contract.behavior_shape:
        new_contract.behavior_shape = slot.behavior_shape

    new_instr = deep_payload.instruction_md.strip() + "\n"
    new_test_code = deep_payload.test_code
    new_f2p = extract_pytest_node_ids(test_filename, new_test_code)

    # Path B (isolated from new_test_code): synthesize reference patch from deepened contract + instruction_md ONLY
    new_edits, new_diff = synthesize_solution_edits(
        llm=llm,
        repo_path=repo_path,
        contract=new_contract,
        instruction_md=new_instr,
        slot=slot,
        tag_prefix=f"deepen_r{round_idx}_",
    )
    return new_contract, new_instr, new_test_code, new_f2p, new_edits, new_diff
