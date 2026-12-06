"""Repository intake, Python AST + PageRank seam discovery, baseline snapshot, and 5-slot planner."""

from __future__ import annotations

import ast
import json
import math
import random
import subprocess
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from task_factory.config import DEFAULT_BASE_COMMIT, SlotSpec


@dataclass(frozen=True)
class SymbolInfo:
    module_path: str
    qualname: str
    kind: str  # "class" | "function" | "method"
    lineno: int
    end_lineno: int
    signature: str


@dataclass
class RepoMap:
    repo_path: Path
    commit_sha: str
    file_ranks: dict[str, float]
    symbols_by_file: dict[str, list[SymbolInfo]]
    public_symbol_names: set[str]

    def format_seam_digest(self, target_files: list[str], max_chars: int = 9000) -> str:
        """Render ranked extension seams for target modules + top connected neighbors."""
        ordered_files = list(dict.fromkeys(target_files))
        for fname, _ in sorted(self.file_ranks.items(), key=lambda kv: kv[1], reverse=True):
            if fname not in ordered_files:
                ordered_files.append(fname)

        lines: list[str] = [f"Repository: pallets/click @ {self.commit_sha}", ""]
        total = 0
        for rel_path in ordered_files:
            syms = self.symbols_by_file.get(rel_path, [])
            rank = self.file_ranks.get(rel_path, 0.0)
            block = [f"### {rel_path} (PageRank={rank:.4f})"]
            for s in syms:
                if s.qualname.startswith("_") and not s.qualname.startswith("__"):
                    continue
                block.append(f"  L{s.lineno}-{s.end_lineno}: {s.kind} {s.signature}")
            section = "\n".join(block) + "\n"
            if total + len(section) > max_chars and rel_path not in target_files:
                continue
            lines.append(section)
            total += len(section)
        return "\n".join(lines)


def verify_clean_checkout(repo_path: Path, expected_sha: str = DEFAULT_BASE_COMMIT) -> str:
    """Verify git checkout exists, matches full 40-char SHA, and has no dirty edits."""
    if not (repo_path / ".git").exists():
        raise RuntimeError(f"Repository checkout not found at {repo_path}")

    sha = subprocess.check_output(
        ["git", "-C", str(repo_path), "rev-parse", "HEAD"],
        text=True,
    ).strip()
    if sha != expected_sha:
        raise RuntimeError(f"Expected baseline commit {expected_sha}, found {sha}")

    dirty = subprocess.check_output(
        ["git", "-C", str(repo_path), "status", "--porcelain"],
        text=True,
    ).strip()
    if dirty:
        raise RuntimeError(
            f"Target checkout {repo_path} is modified (dirty git status):\n{dirty}"
        )
    return sha


def _format_sig(node: ast.FunctionDef | ast.AsyncFunctionDef, prefix: str = "") -> str:
    args = [a.arg for a in node.args.posonlyargs]
    if node.args.posonlyargs:
        args.append("/")
    args.extend(a.arg for a in node.args.args)
    if node.args.vararg:
        args.append(f"*{node.args.vararg.arg}")
    elif node.args.kwonlyargs:
        args.append("*")
    args.extend(a.arg for a in node.args.kwonlyargs)
    if node.args.kwarg:
        args.append(f"**{node.args.kwarg.arg}")
    name = f"{prefix}.{node.name}" if prefix else node.name
    return f"{name}({', '.join(args)})"


def _pagerank(nodes: list[str], edges: dict[tuple[str, str], float], damping: float = 0.85) -> dict[str, float]:
    """Deterministic power-iteration PageRank over weighted file referencer->definer graph."""
    n = len(nodes)
    if n == 0:
        return {}
    outgoing: dict[str, list[tuple[str, float]]] = defaultdict(list)
    out_weight: dict[str, float] = defaultdict(float)
    for (src, dst), w in edges.items():
        if w > 0:
            outgoing[src].append((dst, w))
            out_weight[src] += w

    scores = {node: 1.0 / n for node in nodes}
    base = (1.0 - damping) / n
    for _ in range(40):
        next_scores = {node: base for node in nodes}
        dangling_mass = sum(scores[node] for node in nodes if out_weight[node] == 0.0)
        dangling_share = damping * dangling_mass / n
        for node in nodes:
            next_scores[node] += dangling_share
        for src, targets in outgoing.items():
            total_w = out_weight[src]
            share = damping * scores[src] / total_w
            for dst, w in targets:
                next_scores[dst] += share * w
        scores = next_scores
    return scores


def build_ast_repo_map(repo_path: Path, expected_sha: str = DEFAULT_BASE_COMMIT) -> RepoMap:
    """Parse src/click/*.py via Python AST and rank extension seams with PageRank."""
    sha = verify_clean_checkout(repo_path, expected_sha)
    src_dir = repo_path / "src" / "click"
    py_files = sorted(src_dir.glob("*.py"))

    defines: dict[str, set[str]] = defaultdict(set)
    refs_by_file: dict[str, Counter[str]] = {}
    symbols_by_file: dict[str, list[SymbolInfo]] = {}
    public_symbol_names: set[str] = set()
    rel_paths: list[str] = []

    for fpath in py_files:
        rel = fpath.relative_to(repo_path).as_posix()
        rel_paths.append(rel)
        tree = ast.parse(fpath.read_text(encoding="utf-8"), filename=rel)
        file_syms: list[SymbolInfo] = []
        ref_counts: Counter[str] = Counter()

        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                defines[node.name].add(rel)
                public_symbol_names.add(node.name)
                bases = ", ".join(ast.unparse(b) for b in node.bases)
                file_syms.append(
                    SymbolInfo(
                        module_path=rel,
                        qualname=node.name,
                        kind="class",
                        lineno=node.lineno,
                        end_lineno=node.end_lineno or node.lineno,
                        signature=f"class {node.name}({bases})" if bases else f"class {node.name}",
                    )
                )
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        qual = f"{node.name}.{child.name}"
                        defines[child.name].add(rel)
                        public_symbol_names.add(qual)
                        file_syms.append(
                            SymbolInfo(
                                module_path=rel,
                                qualname=qual,
                                kind="method",
                                lineno=child.lineno,
                                end_lineno=child.end_lineno or child.lineno,
                                signature=_format_sig(child, prefix=node.name),
                            )
                        )
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                defines[node.name].add(rel)
                public_symbol_names.add(node.name)
                file_syms.append(
                    SymbolInfo(
                        module_path=rel,
                        qualname=node.name,
                        kind="function",
                        lineno=node.lineno,
                        end_lineno=node.end_lineno or node.lineno,
                        signature=_format_sig(node),
                    )
                )

        for sub in ast.walk(tree):
            if isinstance(sub, ast.Name):
                ref_counts[sub.id] += 1
            elif isinstance(sub, ast.Attribute):
                ref_counts[sub.attr] += 1

        symbols_by_file[rel] = file_syms
        refs_by_file[rel] = ref_counts

    # Weighted referencer -> definer graph (adapted from Aider repomap.py)
    edges: dict[tuple[str, str], float] = defaultdict(float)
    for rel, counts in refs_by_file.items():
        for ident, count in counts.items():
            definers = defines.get(ident)
            if not definers or len(definers) > 4:
                continue
            weight_mul = 0.2 if ident.startswith("_") else 1.0
            for definer in definers:
                if definer != rel:
                    edges[(rel, definer)] += weight_mul * math.sqrt(count)

    ranks = _pagerank(rel_paths, edges)
    return RepoMap(
        repo_path=repo_path,
        commit_sha=sha,
        file_ranks=ranks,
        symbols_by_file=symbols_by_file,
        public_symbol_names=public_symbol_names,
    )


_SUBSYSTEM_DEFS: dict[str, dict] = {
    "types": {
        "slot_id": "slot_1_param_type",
        "archetype": "ParamType Parsing and Validation",
        "category": "types_parsing",
        "target_files": ["src/click/types.py"],
        "target_classes": ["ParamType", "StringParamType", "Choice"],
        "description": (
            "Introduce a brand-new ParamType subclass (and optional singleton instance "
            "exported from click.types and click.__init__) for structured CLI value parsing, "
            "bounds/unit normalization, and interaction with default_map / envvars / multiple."
        ),
        "variation_constraints": (
            "Modify src/click/types.py (and optional re-export in __init__.py) ONLY. "
            "Do NOT modify Command, Group, HelpFormatter, or CliRunner."
        ),
        "allowed_shapes": [
            "Input Grammar & Parsing",
            "Cross-Feature Interaction & Precedence",
            "Public Extension API & Validation",
        ],
    },
    "parser": {
        "slot_id": "slot_2_option_parser",
        "archetype": "Option Parsing and Argument Policy",
        "category": "option_validation",
        "target_files": ["src/click/parser.py", "src/click/core.py"],
        "target_classes": ["_OptionParser", "Option", "Parameter"],
        "description": (
            "Add a brand-new declarative parsing/validation rule on _OptionParser / Option / Parameter "
            "(such as option mutual-exclusion/implication, shorthand expansion, delimited envvar splitting, "
            "or occurrence/precedence policies with default_map, prompt, and ParameterSource)."
        ),
        "variation_constraints": (
            "Modify _OptionParser in src/click/parser.py and/or Option/Parameter in src/click/core.py ONLY. "
            "Do NOT add a ParamType subclass, do NOT touch HelpFormatter or CliRunner."
        ),
        "allowed_shapes": [
            "Input Grammar & Parsing",
            "Cross-Feature Interaction & Precedence",
            "Public Extension API & Validation",
        ],
    },
    "core": {
        "slot_id": "slot_3_command_lifecycle",
        "archetype": "Command and Group Execution Lifecycle",
        "category": "command_dispatch",
        "target_files": ["src/click/core.py", "src/click/exceptions.py"],
        "target_classes": ["Command", "Group", "Context"],
        "description": (
            "Add a brand-new execution/resolution/lifecycle feature on click.Command, click.Group, or "
            "click.Context (such as subcommand lifecycle hooks with chain/re-entrancy/exception order, "
            "prefix/alias command resolution with context precedence, or execution guard/fallback)."
        ),
        "variation_constraints": (
            "Modify Command, Group, or Context in src/click/core.py (and optional exception in exceptions.py) ONLY "
            "(never Option.__init__ or Parameter). Must remain orthogonal to Option policy and HelpFormatter."
        ),
        "allowed_shapes": [
            "Lifecycle, Ordering & State Transitions",
            "Cross-Feature Interaction & Precedence",
            "Public Extension API & Validation",
        ],
    },
    "formatting": {
        "slot_id": "slot_4_help_formatting",
        "archetype": "Help Formatting and Output Presentation",
        "category": "formatting_ui",
        "target_files": ["src/click/formatting.py", "src/click/core.py"],
        "target_classes": ["HelpFormatter", "Command", "Option"],
        "description": (
            "Add a brand-new help-rendering or text-formatting capability interacting with Command/Option "
            "metadata (such as categorized option help sections respecting hidden/show_default/envvar, "
            "effective-value-origin annotations, or structured help layout helpers on HelpFormatter)."
        ),
        "variation_constraints": (
            "Focus on formatting.py and format_help/format_options/get_help_extra methods. "
            "Do NOT alter ParamType conversion or CliRunner."
        ),
        "allowed_shapes": [
            "Exact Output Rendering & Formatting",
            "Cross-Feature Interaction & Precedence",
        ],
    },
    "testing": {
        "slot_id": "slot_5_testing_runner",
        "archetype": "CliRunner Invocation and Terminal UI",
        "category": "testing_utilities",
        "target_files": ["src/click/testing.py", "src/click/termui.py"],
        "target_classes": ["CliRunner", "Result"],
        "description": (
            "Add a brand-new capability to click.testing.CliRunner / Result or click.termui "
            "(such as structured invocation recording/replay with env/charset/exception preservation, "
            "structured output/JSON validation helpers, or numbered/validated prompt interactions)."
        ),
        "variation_constraints": (
            "Modify src/click/testing.py and/or src/click/termui.py ONLY. "
            "Do NOT touch types.py, parser.py, core.py, or formatting.py."
        ),
        "allowed_shapes": [
            "Public Extension API & Validation",
            "Exact Output Rendering & Formatting",
            "Lifecycle, Ordering & State Transitions",
        ],
    },
    "completion": {
        "slot_id": "slot_6_shell_completion",
        "archetype": "Shell Completion and Line Protocol",
        "category": "shell_completion",
        "target_files": ["src/click/shell_completion.py", "src/click/core.py"],
        "target_classes": ["ShellComplete", "CompletionItem", "Command"],
        "description": (
            "Add a brand-new shell completion capability (such as line-buffer cursor/quoting tokenization, "
            "filtered/grouped completion candidates, or structured completion metadata formatting)."
        ),
        "variation_constraints": (
            "Modify src/click/shell_completion.py (and Command.shell_complete if needed) ONLY. "
            "Do NOT touch types.py, formatting.py, or testing.py."
        ),
        "allowed_shapes": [
            "Input Grammar & Parsing",
            "Exact Output Rendering & Formatting",
            "Public Extension API & Validation",
        ],
    },
}

_BEHAVIOR_SHAPES: list[str] = [
    "Input Grammar & Parsing",
    "Cross-Feature Interaction & Precedence",
    "Lifecycle, Ordering & State Transitions",
    "Exact Output Rendering & Formatting",
    "Public Extension API & Validation",
]


def plan_five_slots(seed: int = 1) -> list[SlotSpec]:
    """Seeded 2-axis planner: assigns 5 distinct Click subsystems x 5 distinct behavior shapes."""
    rng = random.Random(seed)
    subsystems = list(_SUBSYSTEM_DEFS.keys())
    if seed == 1:
        # Canonical clean ordering for seed=1 while guaranteeing 5 distinct subsystems x 5 shapes
        chosen_pairs = [
            ("types", "Input Grammar & Parsing"),
            ("parser", "Cross-Feature Interaction & Precedence"),
            ("core", "Lifecycle, Ordering & State Transitions"),
            ("formatting", "Exact Output Rendering & Formatting"),
            ("testing", "Public Extension API & Validation"),
        ]
    else:
        rng.shuffle(subsystems)
        shapes = list(_BEHAVIOR_SHAPES)
        rng.shuffle(shapes)
        chosen_pairs = []

        def _backtrack(idx: int, used_sub: set[str], acc: list[tuple[str, str]]) -> bool:
            if idx == len(shapes):
                chosen_pairs.extend(acc)
                return True
            shape = shapes[idx]
            candidates = [s for s in subsystems if s not in used_sub and shape in _SUBSYSTEM_DEFS[s]["allowed_shapes"]]
            rng.shuffle(candidates)
            for sub in candidates:
                if _backtrack(idx + 1, used_sub | {sub}, [*acc, (sub, shape)]):
                    return True
            return False

        if not _backtrack(0, set(), []):
            chosen_pairs = [
                ("types", "Input Grammar & Parsing"),
                ("parser", "Cross-Feature Interaction & Precedence"),
                ("core", "Lifecycle, Ordering & State Transitions"),
                ("formatting", "Exact Output Rendering & Formatting"),
                ("testing", "Public Extension API & Validation"),
            ]

    slots: list[SlotSpec] = []
    for sub_key, shape in chosen_pairs:
        cfg = _SUBSYSTEM_DEFS[sub_key]
        slots.append(
            SlotSpec(
                slot_id=cfg["slot_id"],
                archetype=cfg["archetype"],
                behavior_shape=shape,
                category=cfg["category"],
                target_files=list(cfg["target_files"]),
                target_classes=list(cfg["target_classes"]),
                description=cfg["description"],
                variation_constraints=(
                    f"{cfg['variation_constraints']} Behavior shape focus: {shape}."
                ),
            )
        )
    return slots


def collect_docker_baseline_p2p(
    repo_url: str,
    base_commit: str,
    cache_path: Path,
    force: bool = False,
) -> list[str]:
    """Run Click's baseline test suite once inside Python 3.12 Linux Docker to capture exact pass_to_pass IDs."""
    if cache_path.exists() and not force:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        if data.get("base_commit") == base_commit and data.get("pass_to_pass"):
            return data["pass_to_pass"]

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    # Use a temporary container that installs click 8.5.1 cleanly (with git + less) and prints pytest -rA
    script = (
        "apt-get update -qq && "
        "apt-get install -y -qq --no-install-recommends git less ca-certificates >/dev/null && "
        "git clone --quiet "
        f"{repo_url} /app && cd /app && git checkout --quiet {base_commit} && "
        "pip install --no-cache-dir -q -e . pytest==8.4.1 && "
        "pytest -p no:cacheprovider -rA -q tests"
    )
    proc = subprocess.run(
        ["docker", "run", "--rm", "python:3.12-slim", "bash", "-lc", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
    )
    output = proc.stdout + "\n" + proc.stderr
    if proc.returncode != 0:
        raise RuntimeError(f"Baseline Click test suite failed in Docker (rc={proc.returncode}):\n{output[-3000:]}")

    passed_ids: list[str] = []
    for line in output.splitlines():
        if line.startswith("PASSED ") and "::" in line:
            node_id = line[len("PASSED ") :].strip()
            passed_ids.append(node_id)

    if not passed_ids:
        raise RuntimeError(f"No PASSED node IDs extracted from Docker pytest output:\n{output[-2000:]}")

    cache_path.write_text(
        json.dumps(
            {
                "repo_url": repo_url,
                "base_commit": base_commit,
                "count": len(passed_ids),
                "pass_to_pass": passed_ids,
            },
            indent=1,
        ),
        encoding="utf-8",
    )
    return passed_ids
