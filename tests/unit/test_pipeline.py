"""Unit tests for AST/PageRank planner, anchored edits + AST guards, node-ID extraction, and Harbor packaging."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from task_factory.config import (
    DEFAULT_BASE_COMMIT,
    AnchoredEdit,
    CandidateTask,
    FactoryRunState,
    FeatureContract,
    MutationRecord,
    TaskStatus,
)
from task_factory.edits import (
    EditApplicationError,
    apply_anchored_edits_to_dict,
    build_verified_git_diff,
    check_python_ast_guards,
)
from task_factory.mutator import generate_diff_scoped_mutants
from task_factory.packager import package_task
from task_factory.planner import build_ast_repo_map, plan_five_slots, verify_clean_checkout
from task_factory.report import write_evidence_reports
from task_factory.synthesizer import extract_pytest_node_ids

REPO_PATH = Path(__file__).resolve().parents[2] / "repos" / "click"


def test_clean_click_checkout_and_ast_pagerank() -> None:
    if not REPO_PATH.exists():
        pytest.skip("repos/click checkout not present")
    sha = verify_clean_checkout(REPO_PATH, DEFAULT_BASE_COMMIT)
    assert sha == DEFAULT_BASE_COMMIT

    repo_map = build_ast_repo_map(REPO_PATH, DEFAULT_BASE_COMMIT)
    assert "src/click/core.py" in repo_map.file_ranks
    assert "src/click/types.py" in repo_map.file_ranks
    assert repo_map.file_ranks["src/click/core.py"] > 0.0
    assert "Command" in repo_map.public_symbol_names
    assert "ParamType" in repo_map.public_symbol_names
    assert len(plan_five_slots()) == 5


def test_ast_duplicate_method_and_light_import_guards() -> None:
    sample_src = {
        "src/click/types.py": (
            "class CustomType:\n"
            "    def convert(self, value):\n"
            "        return value\n"
        )
    }
    # Duplicate method in same class must be rejected inside apply_anchored_edits_to_dict
    dup_edit = [
        AnchoredEdit(
            file_path="src/click/types.py",
            action="insert_after",
            anchor="    def convert(self, value):\n        return value",
            new_code="    def convert(self, value):\n        return value",
        )
    ]
    with pytest.raises(EditApplicationError, match="Duplicate method"):
        apply_anchored_edits_to_dict(sample_src, dup_edit)

    # Disallowed top-level import must be rejected (Click test_light_imports)
    with pytest.raises(EditApplicationError, match="test_light_imports"):
        check_python_ast_guards(
            "import json\n\nclass CustomType:\n    pass\n",
            "src/click/types.py",
        )


def test_build_verified_git_diff_and_packager_harbor_lint(tmp_path: Path) -> None:
    if not REPO_PATH.exists():
        pytest.skip("repos/click checkout not present")

    edits = [
        AnchoredEdit(
            file_path="src/click/types.py",
            action="insert_after",
            anchor="STRING: t.Final[StringParamType] = StringParamType()",
            new_code=(
                "\n\nclass _DummyFlagType(ParamType):\n"
                '    name = "dummyflag"\n\n'
                "    def convert(self, value, param, ctx):\n"
                "        return str(value)\n"
            ),
        )
    ]
    diff = build_verified_git_diff(REPO_PATH, edits)
    assert "diff --git a/src/click/types.py b/src/click/types.py" in diff

    test_code = (
        "import click\n"
        "from click.types import _DummyFlagType\n\n"
        "def test_dummy_flag_parse():\n"
        "    assert _DummyFlagType().convert('abc', None, None) == 'abc'\n"
    )
    node_ids = extract_pytest_node_ids("test_dummy_flag.py", test_code)
    assert node_ids == ["tests/test_dummy_flag.py::test_dummy_flag_parse"]

    task = CandidateTask(
        slug="click-dummy-flag",
        slot_id="slot_1_param_type",
        archetype="ParamType Parsing and Validation",
        status=TaskStatus.EDITS_VERIFIED,
        contract=FeatureContract(
            slug="click-dummy-flag",
            title="Dummy Flag ParamType",
            slot_id="slot_1_param_type",
            archetype="ParamType Parsing and Validation",
            target_files=["src/click/types.py"],
            public_symbols=["_DummyFlagType"],
            signature_summary="class _DummyFlagType(ParamType)",
            observable_behavior=["Converts value to str"],
            edge_cases_and_errors=["None"],
            non_regression_notes="No impact on existing types",
            why_new_feature_not_bugfix="Adds new type",
        ),
        instruction_md="# Dummy Flag\n\nImplement `_DummyFlagType` in `click.types`.\n",
        test_filename="test_dummy_flag.py",
        test_code=test_code,
        fail_to_pass=node_ids,
        edits=edits,
        reference_diff=diff,
    )

    task_dir = package_task(task, tmp_path / "tasks", pass_to_pass_ids=["tests/test_basic.py::test_ensure_object"])
    assert (task_dir / "instruction.md").is_file()
    assert (task_dir / "task.toml").is_file()
    assert (task_dir / "environment" / "Dockerfile").is_file()
    assert (task_dir / "solution" / "solve.sh").is_file()
    assert (task_dir / "tests" / "test.sh").is_file()
    assert (task_dir / "tests" / "reward.py").is_file()
    assert (task_dir / "tests" / "feature" / "test_dummy_flag.py").is_file()

    # Check LF line endings on shell scripts so Linux Docker executes cleanly
    assert b"\r\n" not in (task_dir / "tests" / "test.sh").read_bytes()
    assert b"\r\n" not in (task_dir / "solution" / "solve.sh").read_bytes()

    # Verify reward.py handles ImportError collection errors as 0.0 cleanly
    import importlib.util

    spec = importlib.util.spec_from_file_location("reward_mod", task_dir / "tests" / "reward.py")
    assert spec and spec.loader
    reward_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reward_mod)

    nop_pytest = (
        "=========================== short test summary info ============================\n"
        "PASSED tests/test_basic.py::test_ensure_object\n"
        "ERROR tests/test_dummy_flag.py - ImportError: cannot import name '_DummyFlagType'\n"
    )
    res_nop = reward_mod.compute_reward(nop_pytest, node_ids, ["tests/test_basic.py::test_ensure_object"])
    assert res_nop["reward"] == 0.0

    oracle_pytest = (
        "=========================== short test summary info ============================\n"
        "PASSED tests/test_basic.py::test_ensure_object\n"
        "PASSED tests/test_arguments.py::test_nargs_envvar[2-a b-expect2]\n"
        "PASSED tests/test_dummy_flag.py::test_dummy_flag_parse\n"
    )
    res_oracle = reward_mod.compute_reward(
        oracle_pytest,
        node_ids,
        [
            "tests/test_basic.py::test_ensure_object",
            "tests/test_arguments.py::test_nargs_envvar[2-a b-expect2]",
        ],
    )
    assert res_oracle["reward"] == 1.0

    # Verify Harbor 0.25.0 `harbor lint` passes cleanly with zero findings
    lint_proc = subprocess.run(
        ["harbor", "lint", str(task_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert lint_proc.returncode == 0, f"harbor lint failed:\n{lint_proc.stdout}\n{lint_proc.stderr}"


def test_diff_scoped_mutator_and_report(tmp_path: Path) -> None:
    if not REPO_PATH.exists():
        pytest.skip("repos/click checkout not present")

    edits = [
        AnchoredEdit(
            file_path="src/click/types.py",
            action="insert_after",
            anchor="STRING: t.Final[StringParamType] = StringParamType()",
            new_code=(
                "\n\nclass _PortRangeType(ParamType):\n"
                '    name = "port"\n\n'
                "    def convert(self, value, param, ctx):\n"
                "        num = int(value)\n"
                "        if num < 1 or num > 65535:\n"
                '            self.fail("out of range", param, ctx)\n'
                "        return num\n"
            ),
        )
    ]
    diff = build_verified_git_diff(REPO_PATH, edits)
    mutants = generate_diff_scoped_mutants(REPO_PATH, diff, max_mutants=6)
    assert len(mutants) >= 3
    ops = {m.operator for m in mutants}
    assert ops & {"InvertCompare", "InvertIfCond", "FlipBoolOp", "TamperReturn"}

    task = CandidateTask(
        slug="click-port-range",
        slot_id="slot_1_param_type",
        archetype="ParamType Parsing and Validation",
        status=TaskStatus.COMPLETED,
        contract=FeatureContract(
            slug="click-port-range",
            title="Port Range ParamType",
            slot_id="slot_1_param_type",
            archetype="ParamType Parsing and Validation",
            target_files=["src/click/types.py"],
            public_symbols=["_PortRangeType"],
            signature_summary="class _PortRangeType(ParamType)",
            observable_behavior=["Validates 1..65535"],
            edge_cases_and_errors=["Raises BadParameter"],
            non_regression_notes="None",
            why_new_feature_not_bugfix="New ParamType",
        ),
        harbor_lint_ok=True,
        nop_reward=0.0,
        oracle_reward=1.0,
        mutation_kill_rate=1.0,
        mutations=[
            MutationRecord(
                mutant_id=m.mutant_id,
                description=m.description,
                file_path=m.file_path,
                killed=True,
                reward_on_mutant=0.0,
            )
            for m in mutants
        ],
    )
    state = FactoryRunState(
        llm_model="test-model",
        llm_provider="test",
        pass_to_pass_ids=["tests/test_basic.py::test_a"],
        tasks={task.slug: task},
        orthogonality_matrix={task.slug: {task.slug: 1.0}},
    )
    summary_path, html_path = write_evidence_reports(state, tmp_path / "evidence")
    assert summary_path.is_file()
    assert html_path.is_file()
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["summary"]["harbor_validated_count"] == 1
    assert summary["summary"]["orthogonality_matrix_clean"] is True


def test_cli_help() -> None:
    proc = subprocess.run(
        ["python", "-m", "task_factory.cli", "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.returncode == 0
    for cmd in ("prepare", "plan", "generate", "validate", "jury", "mutate", "matrix", "diversity", "recheck", "usage", "run-all"):
        assert cmd in proc.stdout


def test_extract_json_payload_preserves_embedded_markdown_fences() -> None:
    from task_factory.llm import extract_json_payload

    sample = json.dumps(
        {
            "instruction_md": "# Example\n\n```python\ndef f(x: list[int]):\n    pass\n```\n",
            "test_filename": "test_example.py",
            "test_code": "def test_ok():\n    assert True\n",
        }
    )
    extracted = extract_json_payload(sample)
    parsed = json.loads(extracted)
    assert parsed["test_filename"] == "test_example.py"


def test_extract_pytest_failures_excerpt_keeps_failures_before_passes() -> None:
    from task_factory.validator import _extract_pytest_failures_excerpt

    log = (
        "=================================== FAILURES ===================================\n"
        "__________________________ test_something_important ____________________________\n"
        "E   TypeError: 'NoneType' object is not callable\n"
        "==================================== PASSES ====================================\n"
        + ("PASSED tests/test_utils/test_style.py::test_x\n" * 500)
        + "=========================== short test summary info ============================\n"
        "FAILED tests/test_x.py::test_something_important - TypeError\n"
    )
    excerpt = _extract_pytest_failures_excerpt(log)
    assert "TypeError: 'NoneType' object is not callable" in excerpt
    assert "short test summary info" in excerpt
    assert "test_style.py" not in excerpt


def test_looks_like_test_invariant_defect_defers_solution_bugs() -> None:
    from task_factory.validator import _looks_like_test_invariant_defect

    # Non-test TypeError ('NoneType' object is not callable) must defer to solution repair first
    assert not _looks_like_test_invariant_defect(
        "E   TypeError: 'NoneType' object is not callable",
        {"p2p_failed": [], "f2p_failed": ["tests/test_x.py::test_a (FAILED)"]},
    )
    # Single test failing solely on Click DeprecationWarning with p2p passing IS a test defect
    assert _looks_like_test_invariant_defect(
        "DeprecationWarning: 'get_binary_stream' is deprecated",
        {"p2p_failed": [], "f2p_failed": ["tests/test_x.py::test_a (FAILED)"]},
    )


def test_coverage_slice_selection() -> None:
    if not REPO_PATH.exists():
        pytest.skip("repos/click checkout not present")
    from task_factory.coverage import select_regression_slice

    edits = [
        AnchoredEdit(
            file_path="src/click/types.py",
            action="insert_after",
            anchor="STRING: t.Final[StringParamType] = StringParamType()",
            new_code="\n\nclass _SliceDummy(ParamType):\n    name = 'slicedummy'\n",
        )
    ]
    diff = build_verified_git_diff(REPO_PATH, edits)
    all_tests = [
        "tests/test_imports.py::test_light_imports",
        "tests/test_types/test_ParamType.py::test_param_type_a",
        "tests/test_types/test_ParamType.py::test_param_type_b",
        "tests/test_basic.py::test_generic_startup",
        "tests/test_utils/test_trap.py::test_trap_case",
    ] + [f"tests/test_other.py::test_extra_{i}" for i in range(100)]

    # Simulate line coverage near line 1415 (STRING: t.Final[StringParamType]) + 25 extra tests
    cov_data = {
        "base_health_passed": True,
        "pass_to_pass": all_tests,
        "line_to_tests": {
            "src/click/types.py": {
                "1415": [1, 2],           # exact line of STRING: t.Final (high specificity)
                "1418": list(range(5, 30)),  # 25 lower-specificity tests nearby
                "1": [0, 3],              # module-import line hit by generic tests
            }
        },
    }
    slc = select_regression_slice(
        coverage_data=cov_data,
        repo_path=REPO_PATH,
        reference_diff=diff,
        cap=20,
        min_slice=5,
        extra_traps=["tests/test_utils/test_trap.py::test_trap_case"],
    )
    assert len(slc) == 20
    assert "tests/test_utils/test_trap.py::test_trap_case" in slc
    assert "tests/test_imports.py::test_light_imports" in slc
    assert "tests/test_types/test_ParamType.py::test_param_type_a" in slc
    # Specific tests (hit 1436 with fewer co-runners) must outrank broad line-1420 tests
    assert slc.index("tests/test_types/test_ParamType.py::test_param_type_a") < slc.index(
        "tests/test_other.py::test_extra_0"
    )


def test_fairness_hygiene_and_grounding_gates() -> None:
    if not REPO_PATH.exists():
        pytest.skip("repos/click checkout not present")
    from task_factory.gates import build_click_vocab, fairness_gate, grounding_gate, hygiene_gate

    vocab = build_click_vocab(REPO_PATH)
    assert "option" in vocab
    assert "badparameter" in vocab

    spec_ok = (
        "# Limit Count\n"
        "Add `max_count` keyword-only argument to `click.Option`. "
        "When exceeded, raise `BadParameter` with message containing `exceeds maximum limit`.\n"
    )
    test_ok = (
        "import click, pytest\n"
        "def test_limit():\n"
        "    opt = click.Option(['--tag'], max_count=2)\n"
        "    with pytest.raises(click.BadParameter, match='exceeds maximum limit'):\n"
        "        raise click.BadParameter('exceeds maximum limit')\n"
    )
    ok, unstated = fairness_gate(spec_ok, test_ok, vocab)
    assert ok, f"Expected fair, got unstated={unstated}"

    test_unfair = (
        "import click, pytest\n"
        "from click import Option\n"
        "def test_secret():\n"
        "    opt = Option(['--tag'], secret_cap=2)\n"
        "    with pytest.raises(click.BadParameter, match='unmentioned zyxwtoken'):\n"
        "        opt.process_value(None, 'abc')\n"
        "    assert 'unmentioned zyxwtoken' in str(opt)\n"
    )
    ok2, unstated2 = fairness_gate(spec_ok, test_unfair, vocab)
    assert not ok2
    assert "unmentioned" in unstated2
    assert "zyxwtoken" in unstated2
    assert "kwarg:secret_cap" in unstated2

    hyg_ok, issues = hygiene_gate("Generated by AI reading reference.diff", "")
    assert not hyg_ok and len(issues) >= 2
    gnd_ok, _ = grounding_gate("--- a/src/click/core.py\n+++ b/src/click/core.py\n@@ -1 +1 @@\n+x=1\n+y=2\n+z=3\n")
    assert gnd_ok


def test_two_axis_planner_and_diversity_jaccard(tmp_path: Path) -> None:
    if not REPO_PATH.exists():
        pytest.skip("repos/click checkout not present")
    from task_factory.diversity import measure_diversity, write_diversity_report

    slots_s1 = plan_five_slots(seed=1)
    slots_s2 = plan_five_slots(seed=2)
    assert len(slots_s1) == 5
    assert len({s.slot_id for s in slots_s1}) == 5
    assert len({s.behavior_shape for s in slots_s1}) == 5
    assert [(s.slot_id, s.behavior_shape) for s in slots_s1] == [
        (s.slot_id, s.behavior_shape) for s in plan_five_slots(seed=1)
    ]
    assert len({s.behavior_shape for s in slots_s2}) == 5

    t1 = CandidateTask(
        slug="task-alpha",
        slot_id="slot_1",
        archetype="ParamType",
        behavior_shape="Input Grammar & Parsing",
        instruction_md="Parse duration units seconds minutes hours bounds clamp.",
        pass_to_pass_ids=["tests/test_types/test_a.py::test_1", "tests/test_types/test_a.py::test_2"],
        reference_diff="--- a/src/click/types.py\n+++ b/src/click/types.py\n@@ -10,1 +10,3 @@\n+class DurationType:\n+    pass\n",
    )
    t2 = CandidateTask(
        slug="task-beta",
        slot_id="slot_2",
        archetype="Help Formatting",
        behavior_shape="Exact Output Rendering & Formatting",
        instruction_md="Group help options sections headings formatting order.",
        pass_to_pass_ids=["tests/test_formatting.py::test_h1", "tests/test_formatting.py::test_h2"],
        reference_diff="--- a/src/click/formatting.py\n+++ b/src/click/formatting.py\n@@ -10,1 +10,3 @@\n+def write_section():\n+    pass\n",
    )
    div = measure_diversity([t1, t2], REPO_PATH)
    assert div["pair_count"] == 1
    assert div["max_similarity"] < 0.2
    assert not div["near_duplicates"]

    dup_div = measure_diversity([t1, t1.model_copy(update={"slug": "task-alpha-clone"})], REPO_PATH)
    assert dup_div["max_similarity"] == 1.0
    assert len(dup_div["near_duplicates"]) == 1

    md_path = write_diversity_report(div, tmp_path / "diversity.md")
    assert md_path.is_file() and "Measured Variation Report" in md_path.read_text(encoding="utf-8")


def test_llm_role_routing_cache_tokens_and_budget(tmp_path: Path) -> None:
    from task_factory.config import LLMProviderEndpoint, LLMSettings
    from task_factory.llm import BudgetExceededError, CachedLLMClient

    gen_ep = LLMProviderEndpoint(
        provider_label="groq",
        base_url="https://api.groq.com/openai/v1",
        api_key="test-key",
        model="openai/gpt-oss-120b",
    )
    jury_ep = LLMProviderEndpoint(
        provider_label="groq",
        base_url="https://api.groq.com/openai/v1",
        api_key="test-key",
        model="qwen/qwen3.8-27b",
    )
    settings = LLMSettings(
        base_url=gen_ep.base_url,
        api_key=gen_ep.api_key,
        model=gen_ep.model,
        provider_label="groq",
        generator_endpoints=[gen_ep],
        juror_endpoints=[jury_ep],
        generator_model="groq/openai/gpt-oss-120b",
        juror_model="groq/qwen/qwen3.8-27b",
        budget_usd=0.0001,
        budget_includes_equiv=True,
    )
    client = CachedLLMClient(settings=settings, cache_dir=tmp_path / "llm_cache")
    assert client.endpoints_for("generator")[0].model == "openai/gpt-oss-120b"
    assert client.endpoints_for("juror")[0].model == "qwen/qwen3.8-27b"

    # Seed legacy cache entry missing prompt_tokens/completion_tokens to verify recovery on cache hit
    cache_path = client._cache_key("sys", "usr prompt text here", "t1", "generator", 0.2)
    cache_path.write_text(
        json.dumps({"tag": "t1", "model": "openai/gpt-oss-120b", "provider_model": "groq/openai/gpt-oss-120b", "content": '{"ok": true}'}),
        encoding="utf-8",
    )
    snap = client.snapshot_usage()
    res = client.complete_text(system_prompt="sys", user_prompt="usr prompt text here", tag="t1", role="generator")
    assert res == '{"ok": true}'
    delta = client.delta_usage(snap)
    assert delta["cache_hits"] == 1
    assert delta["prompt_tokens"] > 0
    assert delta["completion_tokens"] > 0

    # Budget cap triggers when equiv_cost_usd exceeds tight budget before live call
    client.usage.equiv_cost_usd = 0.01
    with pytest.raises(BudgetExceededError):
        client.complete_text(system_prompt="sys", user_prompt="uncached prompt", tag="t2", role="generator")


def test_jury_grade_parsing_and_pipeline_run_report(tmp_path: Path) -> None:
    from task_factory.jury import parse_jury_grades

    summary = parse_jury_grades(
        [
            {"attempt": 0, "reward": 1.0, "f2p_failed": [], "traps": []},
            {
                "attempt": 1,
                "reward": 0.5,
                "f2p_failed": ["tests/test_feat.py::test_edge (FAILED)"],
                "traps": ["tests/test_basic.py::test_ensure_object"],
            },
            {"attempt": 2, "reward": 1.0, "f2p_failed": [], "traps": ["tests/test_options.py::test_reg"]},
        ],
        k=3,
    )
    # Attempt 2 broke a trap test so it is NOT counted as solved!
    assert summary["solved_count"] == 1
    assert summary["solve_rate"] == round(1 / 3, 4)
    assert "tests/test_feat.py::test_edge" in summary["failed_tests"]
    assert "tests/test_basic.py::test_ensure_object" in summary["regression_traps"]
    assert "tests/test_options.py::test_reg" in summary["regression_traps"]

    t = CandidateTask(
        slug="click-x",
        slot_id="slot_1",
        archetype="ParamType",
        behavior_shape="Input Grammar & Parsing",
        harbor_lint_ok=True,
        nop_reward=0.0,
        oracle_reward=1.0,
        first_pass=True,
        fairness_ok=True,
        pass_to_pass_ids=["tests/test_basic.py::test_a"],
        pass_to_pass_count=1,
        jury_solve_rate=0.3333,
        jury_solved_count=1,
        jury_attempts=3,
        api_calls=4,
        prompt_tokens=1200,
        completion_tokens=400,
        equiv_cost_usd=0.0005,
        wall_time_sec=12.5,
    )
    state = FactoryRunState(
        seed=1,
        generator_model="groq/openai/gpt-oss-120b",
        juror_model="groq/qwen/qwen3.8-27b",
        base_health_passed=True,
        pass_to_pass_ids=["tests/test_basic.py::test_a", "tests/test_basic.py::test_b"],
        tasks={t.slug: t},
        orthogonality_matrix={t.slug: {t.slug: 1.0}},
    )
    summary_path, html_path = write_evidence_reports(state, tmp_path / "evidence")
    pipeline_run_path = tmp_path / "evidence" / "pipeline_run.json"
    assert summary_path.is_file() and html_path.is_file() and pipeline_run_path.is_file()
    pr = json.loads(pipeline_run_path.read_text(encoding="utf-8"))
    assert pr["totals"]["first_pass_yield"] == 1.0
    assert pr["tasks"][0]["jury_solve_rate"] == 0.3333





