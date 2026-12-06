"""Measured variation: per-package fingerprinting (changed symbols, P2P slice, spec terms) & Jaccard matrix."""

from __future__ import annotations

import ast
import re
from pathlib import Path

from task_factory.config import CandidateTask
from task_factory.coverage import parse_diff_old_hunks

_SPEC_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "into", "when", "where",
        "are", "was", "were", "been", "being", "have", "has", "had", "does", "did",
        "not", "nor", "but", "yet", "can", "could", "should", "would", "may", "might",
        "will", "shall", "must", "only", "all", "any", "each", "both", "more", "most",
        "less", "than", "then", "also", "such", "use", "used", "using", "none", "true",
        "false", "self", "cls", "click", "python", "example", "rule", "rules", "note",
        "existing", "behavior", "behavior", "return", "returns", "raises", "raised",
        "default", "defaults", "option", "command", "parameter", "value", "values",
        "string", "bool", "int", "list", "dict", "str", "optional", "import", "def",
        "class", "error", "invalid", "missing", "preserve", "unchanged", "spec",
    }
)

_TERM_RE = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]{2,}")


def _extract_changed_symbols(task: CandidateTask, repo_path: Path) -> tuple[set[str], set[str]]:
    """Extract (files_changed, symbol_identifiers) from reference_diff + baseline AST."""
    files_changed: set[str] = set()
    symbols: set[str] = set()

    hunks = parse_diff_old_hunks(task.reference_diff)
    for rel, ranges in hunks.items():
        files_changed.add(rel)
        fpath = repo_path / rel
        if fpath.is_file():
            try:
                tree = ast.parse(fpath.read_text(encoding="utf-8"), filename=rel)
                for node in tree.body:
                    n_lo = node.lineno
                    n_hi = node.end_lineno or n_lo
                    if isinstance(node, ast.ClassDef):
                        if any(not (hi < n_lo or lo > n_hi) for lo, hi in ranges):
                            symbols.add(f"{rel}:{node.name}")
                        for child in node.body:
                            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                                c_lo = child.lineno
                                c_hi = child.end_lineno or c_lo
                                if any(not (hi < c_lo or lo > c_hi) for lo, hi in ranges):
                                    symbols.add(f"{rel}:{node.name}.{child.name}")
                    elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        if any(not (hi < n_lo or lo > n_hi) for lo, hi in ranges):
                            symbols.add(f"{rel}:{node.name}")
            except SyntaxError:
                pass

    # Also capture brand-new classes/defs added inside the diff itself
    cur_file = ""
    for line in task.reference_diff.splitlines():
        if line.startswith("+++ b/"):
            cur_file = line[len("+++ b/") :].strip()
            files_changed.add(cur_file)
        elif line.startswith("+") and not line.startswith("+++"):
            code_line = line[1:].strip()
            m_cls = re.match(r"class\s+([A-Za-z_][A-Za-z0-9_]*)", code_line)
            if m_cls:
                symbols.add(f"{cur_file}:{m_cls.group(1)}")
            m_def = re.match(r"(?:async\s+)?def\s+([A-Za-z_][A-Za-z0-9_]*)", code_line)
            if m_def:
                symbols.add(f"{cur_file}:{m_def.group(1)}")

    if not symbols and task.contract:
        for sym in task.contract.public_symbols:
            symbols.add(sym)

    return files_changed, symbols


def _extract_spec_terms(instruction_md: str) -> set[str]:
    terms: set[str] = set()
    for raw in _TERM_RE.findall(instruction_md):
        low = raw.lower()
        if low in _SPEC_STOPWORDS or low.isdigit():
            continue
        terms.add(low)
    return terms


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 0.0
    union = a | b
    return round(len(a & b) / len(union), 4) if union else 0.0


def measure_diversity(
    tasks: list[CandidateTask],
    repo_path: Path,
    threshold: float = 0.5,
) -> dict:
    """Compute pairwise mean Jaccard overlap across changed symbols, P2P slices, and spec terms."""
    fingerprints: list[dict] = []
    for t in tasks:
        files_changed, symbols = _extract_changed_symbols(t, repo_path)
        p2p = set(t.pass_to_pass_ids)
        terms = _extract_spec_terms(t.instruction_md)
        fingerprints.append(
            {
                "slug": t.slug,
                "archetype": t.archetype,
                "behavior_shape": t.behavior_shape or (t.contract.behavior_shape if t.contract else ""),
                "files_changed": sorted(files_changed),
                "symbols": symbols,
                "p2p": p2p,
                "terms": terms,
            }
        )

    pairs: list[dict] = []
    for i in range(len(fingerprints)):
        for j in range(i + 1, len(fingerprints)):
            fa = fingerprints[i]
            fb = fingerprints[j]
            j_sym = jaccard(fa["symbols"], fb["symbols"])
            j_p2p = jaccard(fa["p2p"], fb["p2p"])
            j_term = jaccard(fa["terms"], fb["terms"])
            sim = round((j_sym + j_p2p + j_term) / 3.0, 4)
            pairs.append(
                {
                    "a": fa["slug"],
                    "b": fb["slug"],
                    "symbols": j_sym,
                    "p2p": j_p2p,
                    "terms": j_term,
                    "similarity": sim,
                    "near_duplicate": sim >= threshold,
                }
            )

    pairs.sort(key=lambda r: (-r["similarity"], r["a"], r["b"]))
    max_sim = max((p["similarity"] for p in pairs), default=0.0)
    mean_sim = round(sum(p["similarity"] for p in pairs) / len(pairs), 4) if pairs else 0.0
    near_dups = [p for p in pairs if p["near_duplicate"]]

    return {
        "threshold": threshold,
        "task_count": len(tasks),
        "pair_count": len(pairs),
        "max_similarity": max_sim,
        "mean_similarity": mean_sim,
        "near_duplicates": near_dups,
        "tasks": [
            {
                "slug": fp["slug"],
                "archetype": fp["archetype"],
                "behavior_shape": fp["behavior_shape"],
                "files_changed": fp["files_changed"],
                "symbols_count": len(fp["symbols"]),
                "p2p_count": len(fp["p2p"]),
                "spec_terms_count": len(fp["terms"]),
            }
            for fp in fingerprints
        ],
        "pairs": pairs,
    }


def render_diversity_markdown(result: dict) -> str:
    lines = [
        "# Measured Variation Report",
        "",
        f"{result['task_count']} packages, {result['pair_count']} pairs. "
        "Similarity = mean Jaccard overlap of changed symbols, coverage-selected regression tests, "
        f"and spec terms (0 = nothing shared, 1 = identical). Near-duplicate threshold: {result['threshold']}.",
        "",
        "| Task | Subsystem x Shape | Files changed | Symbols | P2P tests | Spec terms |",
        "|---|---|---|---:|---:|---:|",
    ]
    for t in result["tasks"]:
        files = ", ".join(f.removeprefix("src/click/") for f in t["files_changed"]) or "-"
        cell = f"{t['archetype']} x {t['behavior_shape'] or '-'}"
        lines.append(
            f"| `{t['slug']}` | {cell} | {files} | {t['symbols_count']} | {t['p2p_count']} | {t['spec_terms_count']} |"
        )

    lines.extend(
        [
            "",
            "| Pair | Symbols | P2P | Terms | Similarity |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for p in result["pairs"]:
        lines.append(
            f"| `{p['a']}` / `{p['b']}` | {p['symbols']:.2f} | {p['p2p']:.2f} | {p['terms']:.2f} | **{p['similarity']:.2f}** |"
        )

    lines.extend(
        [
            "",
            f"Max similarity **{result['max_similarity']:.4f}**, mean **{result['mean_similarity']:.4f}**; "
            f"**{len(result['near_duplicates'])}** pair(s) above threshold `{result['threshold']}`.",
            "",
        ]
    )
    return "\n".join(lines)


def write_diversity_report(result: dict, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_diversity_markdown(result), encoding="utf-8")
    return out_path
