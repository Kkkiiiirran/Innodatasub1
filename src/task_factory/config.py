"""Configuration, pinned repo metadata, and pipeline state models."""

from __future__ import annotations

import os
import re
from enum import Enum
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field

DEFAULT_REPO_URL = "https://github.com/pallets/click"
DEFAULT_BASE_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"  # pallets/click v8.5.1
DEFAULT_LICENSE = "BSD-3-Clause"

# Must stay in sync with repos/click/tests/test_imports.py (Linux branch)
CLICK_ALLOWED_TOP_IMPORTS = frozenset(
    {
        "__future__",
        "abc",
        "codecs",
        "collections",
        "collections.abc",
        "configparser",
        "contextlib",
        "datetime",
        "enum",
        "errno",
        "fcntl",
        "functools",
        "gettext",
        "inspect",
        "io",
        "itertools",
        "os",
        "re",
        "stat",
        "struct",
        "sys",
        "threading",
        "types",
        "typing",
        "uuid",
        "weakref",
    }
)


class TaskStatus(str, Enum):
    PLANNED = "PLANNED"
    SYNTHESIZED = "SYNTHESIZED"
    EDITS_VERIFIED = "EDITS_VERIFIED"
    PACKAGED = "PACKAGED"
    HARBOR_PASSED = "HARBOR_PASSED"
    MUTATION_PASSED = "MUTATION_PASSED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class LLMProviderEndpoint(BaseModel):
    provider_label: str
    base_url: str
    api_key: str
    model: str
    # Env var name of the key (not the secret). Lets one provider expose several keys, each with its own quota state.
    key_id: str = ""


# Approximate commercial equivalent USD per 1M tokens for logging token-value telemetry on free endpoints.
EQUIV_PRICE_PER_1M: dict[str, tuple[float, float]] = {
    "openai/gpt-oss-120b": (0.15, 0.60),
    "openai/gpt-oss-20b": (0.075, 0.30),
    "qwen/qwen3.8-27b": (0.10, 0.30),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-3.1-flash-lite-preview": (0.10, 0.40),
    "gemini-3-flash-preview": (0.15, 0.60),
    "nvidia/nemotron-3-ultra-550b-a55b:free": (0.30, 0.90),
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "gpt-4o-mini": (0.15, 0.60),
    # Bedrock / OpenRouter Claude 5.5 (global on-demand-ish)
    "anthropic.claude-haiku-5-5": (0.10, 0.50),
    "anthropic.claude-sonnet-5-5": (2.00, 10.00),
    "anthropic.claude-opus-5-5": (4.00, 20.00),
    "us.anthropic.claude-haiku-5-5": (0.10, 0.50),
    "us.anthropic.claude-sonnet-5-5": (2.00, 10.00),
    "us.anthropic.claude-opus-5-5": (4.00, 20.00),
    "anthropic/claude-haiku-5.5": (0.10, 0.50),
    "anthropic/claude-sonnet-5.5": (2.00, 10.00),
    "anthropic/claude-opus-5.5": (4.00, 20.00),
    "amazon.nova-lite-v1:0": (0.06, 0.24),
    "amazon.nova-pro-v1:0": (0.80, 3.20),
    "us.amazon.nova-lite-v1:0": (0.06, 0.24),
    "us.amazon.nova-pro-v1:0": (0.80, 3.20),
}


def estimate_model_cost(model_label: str, prompt_tokens: int, completion_tokens: int) -> tuple[float, float]:
    """Return (actual_cost_usd, equiv_cost_usd). Free-tier providers record $0.0 actual spend."""
    lower = model_label.lower()
    bare = model_label
    for prefix in ("groq/", "google-gemini/", "openrouter/", "openai/", "bedrock/"):
        if lower.startswith(prefix):
            bare = model_label.split("/", 1)[1]
            break
    in_rate, out_rate = EQUIV_PRICE_PER_1M.get(bare, EQUIV_PRICE_PER_1M.get(bare.lower(), (0.20, 0.60)))
    equiv = (prompt_tokens * in_rate + completion_tokens * out_rate) / 1_000_000.0
    paid_provider = lower.startswith(("bedrock/", "openai/", "openrouter/")) and ":free" not in lower
    is_free = (
        not paid_provider
        and (
            lower.startswith(("groq/", "google-gemini/", "ollama/"))
            or ":free" in lower
            or os.getenv("FACTORY_FREE_TIER", "1").strip() == "1"
        )
    )
    actual = 0.0 if is_free else equiv
    return round(actual, 6), round(equiv, 6)


class LLMSettings(BaseModel):
    base_url: str
    api_key: str
    model: str
    temperature: float = 0.2
    max_tokens: int = 4096
    timeout_sec: int = 120
    provider_label: str = "openai-compatible"
    fallback_providers: list[LLMProviderEndpoint] = Field(default_factory=list)
    generator_endpoints: list[LLMProviderEndpoint] = Field(default_factory=list)
    juror_endpoints: list[LLMProviderEndpoint] = Field(default_factory=list)
    generator_model: str = ""
    juror_model: str = ""
    budget_usd: float = 25.0
    budget_includes_equiv: bool = True

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> "LLMSettings":
        if env_file and env_file.exists():
            # Explicit --env-file / Path(".env") must win over stale process env
            # (e.g. a previous FACTORY_JURY_MODEL left in the shell).
            load_dotenv(env_file, override=True)
        else:
            load_dotenv(override=False)

        def _get_ci(name: str) -> str:
            val = os.getenv(name, "").strip()
            if val:
                return val
            target = name.lower()
            for k, v in os.environ.items():
                if k.lower() == target and v.strip():
                    return v.strip()
            return ""

        explicit_key = _get_ci("LLM_API_KEY")
        explicit_url = _get_ci("LLM_BASE_URL")
        explicit_model = _get_ci("LLM_MODEL")
        gen_pref = _get_ci("FACTORY_GEN_MODEL")
        jury_pref = _get_ci("FACTORY_JURY_MODEL")
        temperature = float(os.getenv("LLM_TEMPERATURE", "0.2"))
        max_tokens = int(os.getenv("LLM_MAX_TOKENS", "4096"))
        timeout_sec = int(os.getenv("LLM_TIMEOUT_SEC", "120"))
        budget_usd = float(os.getenv("FACTORY_BUDGET_USD", "25.0"))
        budget_includes_equiv = os.getenv("FACTORY_BUDGET_EQUIV", "1").strip() != "0"

        # Collect all available free/standard provider endpoints in priority order
        provider_specs = [
            (
                ("GROQ_API_KEY", "Groq_LLM_API_KEY"),
                "https://api.groq.com/openai/v1",
                "qwen/qwen3.8-27b",
                "groq",
            ),
            (
                ("GROQ_API_KEY", "Groq_LLM_API_KEY"),
                "https://api.groq.com/openai/v1",
                "openai/gpt-oss-120b",
                "groq",
            ),
            (
                ("GROQ_API_KEY", "Groq_LLM_API_KEY"),
                "https://api.groq.com/openai/v1",
                "openai/gpt-oss-20b",
                "groq",
            ),
            (
                ("GEMINI_API_KEY", "GOOGLE_API_KEY", "google_LLM_API_KEY"),
                "https://generativelanguage.googleapis.com/v1beta/openai/",
                "gemini-3.1-flash-lite-preview",
                "google-gemini",
            ),
            (
                ("GEMINI_API_KEY", "GOOGLE_API_KEY", "google_LLM_API_KEY"),
                "https://generativelanguage.googleapis.com/v1beta/openai/",
                "gemini-3-flash-preview",
                "google-gemini",
            ),
            (
                ("OPENROUTER_API_KEY", "open_router_LLM_API_KEY"),
                "https://openrouter.ai/api/v1",
                "nvidia/nemotron-3-ultra-550b-a55b:free",
                "openrouter",
            ),
            (
                ("OPENAI_API_KEY",),
                "https://api.openai.com/v1",
                "gpt-4o-mini",
                "openai",
            ),
        ]

        def _collect_groq_keys() -> list[tuple[str, str]]:
            # Every Groq key in the env: GROQ_API_KEY, Groq_LLM_API_KEY, Groq1_LLM_API_KEY, Grok2_LLM_API_KEY, ...
            # Keys with identical values are kept once (same account -> same quota).
            pattern = re.compile(r"^(?:groq|grok)\d*_llm_api_key$|^groq_api_key$", re.IGNORECASE)
            found: list[tuple[str, str]] = []
            seen_values: set[str] = set()
            for name in sorted(os.environ.keys(), key=str.lower):
                if not pattern.match(name):
                    continue
                value = os.environ[name].strip()
                if value and value not in seen_values:
                    seen_values.add(value)
                    found.append((name, value))
            return found

        groq_keys = _collect_groq_keys()
        discovered: list[LLMProviderEndpoint] = []
        for key_names, default_url, default_model, label in provider_specs:
            if label == "groq":
                for key_id, key_value in groq_keys:
                    discovered.append(
                        LLMProviderEndpoint(
                            provider_label=label,
                            base_url=default_url,
                            api_key=key_value,
                            model=default_model,
                            key_id=key_id,
                        )
                    )
                continue
            val = ""
            for kn in key_names:
                val = _get_ci(kn)
                if val:
                    break
            if val:
                discovered.append(
                    LLMProviderEndpoint(
                        provider_label=label,
                        base_url=default_url,
                        api_key=val,
                        model=default_model,
                    )
                )

        # Amazon Bedrock (SigV4 via boto3; api_key holds access key id for identity only).
        aws_key = _get_ci("AWS_ACCESS_KEY_ID")
        aws_secret = _get_ci("AWS_SECRET_ACCESS_KEY")
        aws_region = _get_ci("AWS_DEFAULT_REGION") or _get_ci("AWS_REGION") or "us-east-1"
        if aws_key and aws_secret:
            bedrock_jury = (
                _get_ci("BEDROCK_JURY_MODEL")
                or _get_ci("BEDROCK_MODEL_ID")
                or "us.anthropic.claude-haiku-5-5"
            )
            bedrock_gen = _get_ci("BEDROCK_GEN_MODEL") or "us.anthropic.claude-sonnet-5-5"
            for mid in (bedrock_jury, bedrock_gen):
                discovered.append(
                    LLMProviderEndpoint(
                        provider_label="bedrock",
                        base_url=f"bedrock:{aws_region}",
                        api_key=aws_key,
                        model=mid,
                        key_id="AWS",
                    )
                )
            # Keep secret available to the Bedrock client via env (boto3 default chain).
            os.environ.setdefault("AWS_ACCESS_KEY_ID", aws_key)
            os.environ.setdefault("AWS_SECRET_ACCESS_KEY", aws_secret)
            os.environ.setdefault("AWS_DEFAULT_REGION", aws_region)

        def _match_or_build(pref: str, pool: list[LLMProviderEndpoint]) -> list[LLMProviderEndpoint]:
            if not pref:
                return []
            norm = pref.strip()
            matched = [
                ep
                for ep in pool
                if f"{ep.provider_label}/{ep.model}" == norm or ep.model == norm
            ]
            if matched:
                return matched
            # Allow specifying "<provider>/<model>" where provider is already configured
            if "/" in norm:
                prov, mod = norm.split("/", 1)
                for ep in pool:
                    if ep.provider_label == prov:
                        return [
                            LLMProviderEndpoint(
                                provider_label=prov,
                                base_url=ep.base_url,
                                api_key=ep.api_key,
                                model=mod,
                            )
                        ]
            if pool:
                ep0 = pool[0]
                return [
                    LLMProviderEndpoint(
                        provider_label=ep0.provider_label,
                        base_url=ep0.base_url,
                        api_key=ep0.api_key,
                        model=norm,
                    )
                ]
            return []

        def _dedupe_eps(eps: list[LLMProviderEndpoint]) -> list[LLMProviderEndpoint]:
            out: list[LLMProviderEndpoint] = []
            seen: set[tuple[str, str, str]] = set()
            for ep in eps:
                key = (ep.provider_label, ep.model, ep.key_id)
                if key not in seen:
                    seen.add(key)
                    out.append(ep)
            return out

        def _build_roles(all_eps: list[LLMProviderEndpoint]) -> tuple[list[LLMProviderEndpoint], list[LLMProviderEndpoint]]:
            # Generator priority: strongest free model first (gpt-oss-120b -> gemini-3.1-flash-lite -> qwen3.8-27b -> nemotron)
            gen_order = [
                "groq/openai/gpt-oss-120b",
                "google-gemini/gemini-3.1-flash-lite-preview",
                "google-gemini/gemini-3-flash-preview",
                "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free",
                "groq/qwen/qwen3.8-27b",
            ]
            # Weak juror priority: smallest free model first (never fall back to the stronger gpt-oss-120b generator)
            jury_order = [
                "groq/qwen/qwen3.8-27b",
                "groq/openai/gpt-oss-20b",
                "google-gemini/gemini-3.1-flash-lite-preview",
                "google-gemini/gemini-3-flash-preview",
                "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free",
            ]
            # One label can map to several endpoints (one per Groq key); keep them all, in key order.
            by_label: dict[str, list[LLMProviderEndpoint]] = {}
            for ep in all_eps:
                by_label.setdefault(f"{ep.provider_label}/{ep.model}", []).append(ep)

            gen_eps = _match_or_build(gen_pref, all_eps)
            if gen_pref and gen_eps:
                primary_prov = gen_eps[0].provider_label
                for ep in all_eps:
                    if ep.provider_label == primary_prov:
                        gen_eps.append(ep)
                # Cheap same-catalog fallbacks only after preferred provider exhausts.
                for lbl in gen_order:
                    gen_eps.extend(by_label.get(lbl, []))
            else:
                for lbl in gen_order:
                    gen_eps.extend(by_label.get(lbl, []))
                gen_eps.extend(all_eps)
            gen_eps = _dedupe_eps(gen_eps)

            jury_eps = _match_or_build(jury_pref, all_eps)
            # When an explicit juror is configured, keep it primary and only allow
            # same-provider backups (avoid free-tier Groq contaminating Haiku scores).
            if jury_pref and jury_eps:
                primary_prov = jury_eps[0].provider_label
                for ep in all_eps:
                    if ep.provider_label == primary_prov:
                        jury_eps.append(ep)
            else:
                for lbl in jury_order:
                    jury_eps.extend(by_label.get(lbl, []))
                if not jury_eps:
                    jury_eps = list(all_eps)
            jury_eps = _dedupe_eps(jury_eps)
            return gen_eps, jury_eps

        if explicit_key:
            primary = LLMProviderEndpoint(
                provider_label=explicit_url or "custom",
                base_url=explicit_url or "https://api.groq.com/openai/v1",
                api_key=explicit_key,
                model=explicit_model or "llama-3.3-70b-versatile",
            )
            fallbacks = [ep for ep in discovered if ep.base_url != primary.base_url]
            all_eps = [primary, *fallbacks]
            gen_eps, jury_eps = _build_roles(all_eps)
            return cls(
                base_url=primary.base_url,
                api_key=primary.api_key,
                model=primary.model,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout_sec=timeout_sec,
                provider_label=primary.provider_label,
                fallback_providers=fallbacks,
                generator_endpoints=gen_eps,
                juror_endpoints=jury_eps,
                generator_model=f"{gen_eps[0].provider_label}/{gen_eps[0].model}" if gen_eps else primary.model,
                juror_model=f"{jury_eps[0].provider_label}/{jury_eps[0].model}" if jury_eps else primary.model,
                budget_usd=budget_usd,
                budget_includes_equiv=budget_includes_equiv,
            )

        if discovered:
            primary = discovered[0]
            rest = discovered[1:]
            if explicit_url:
                for idx, ep in enumerate(discovered):
                    if explicit_url.rstrip("/") == ep.base_url.rstrip("/"):
                        chosen_model = explicit_model or ep.model
                        if chosen_model == "llama-3.3-70b-versatile" and ep.provider_label == "groq":
                            chosen_model = ep.model
                        primary = LLMProviderEndpoint(
                            provider_label=ep.provider_label,
                            base_url=explicit_url,
                            api_key=ep.api_key,
                            model=chosen_model,
                            key_id=ep.key_id,
                        )
                        rest = [e for j, e in enumerate(discovered) if j != idx]
                        break
            elif explicit_model and primary.provider_label == "groq":
                primary = primary.model_copy(update={"model": explicit_model})

            all_eps = _dedupe_eps([primary, *rest, *discovered])
            gen_eps, jury_eps = _build_roles(all_eps)
            return cls(
                base_url=primary.base_url,
                api_key=primary.api_key,
                model=primary.model,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout_sec=timeout_sec,
                provider_label=primary.provider_label,
                fallback_providers=rest,
                generator_endpoints=gen_eps,
                juror_endpoints=jury_eps,
                generator_model=f"{gen_eps[0].provider_label}/{gen_eps[0].model}" if gen_eps else primary.model,
                juror_model=f"{jury_eps[0].provider_label}/{jury_eps[0].model}" if jury_eps else primary.model,
                budget_usd=budget_usd,
                budget_includes_equiv=budget_includes_equiv,
            )

        raise RuntimeError(
            "No LLM API key found. Copy .env.example to .env and set LLM_API_KEY "
            "(or GROQ_API_KEY / Groq_LLM_API_KEY / GEMINI_API_KEY / google_LLM_API_KEY / OPENROUTER_API_KEY)."
        )


class SlotSpec(BaseModel):
    slot_id: str
    archetype: str
    behavior_shape: str = ""
    category: str
    target_files: list[str]
    target_classes: list[str]
    description: str
    variation_constraints: str


class FeatureContract(BaseModel):
    slug: str
    title: str
    slot_id: str
    archetype: str
    behavior_shape: str = ""
    target_files: list[str]
    public_symbols: list[str]
    signature_summary: str
    observable_behavior: list[str]
    edge_cases_and_errors: list[str]
    non_regression_notes: str
    why_new_feature_not_bugfix: str


class AnchoredEdit(BaseModel):
    file_path: str
    action: Literal["replace_block", "insert_after", "insert_before"]
    anchor: str
    new_code: str


class MutationRecord(BaseModel):
    mutant_id: str
    description: str
    file_path: str
    killed: bool
    reward_on_mutant: float | None = None


class JuryRoundRecord(BaseModel):
    round_idx: int
    k: int
    solved_count: int
    solve_rate: float
    rewards: list[float] = Field(default_factory=list)
    failed_tests: list[str] = Field(default_factory=list)
    regression_traps: list[str] = Field(default_factory=list)
    deepen_mechanism: str = ""
    deepen_kept: bool = False


class CandidateTask(BaseModel):
    slug: str
    slot_id: str
    archetype: str
    behavior_shape: str = ""
    status: TaskStatus = TaskStatus.PLANNED
    contract: FeatureContract | None = None
    instruction_md: str = ""
    test_filename: str = ""
    test_code: str = ""
    fail_to_pass: list[str] = Field(default_factory=list)
    pass_to_pass_ids: list[str] = Field(default_factory=list)
    pass_to_pass_count: int = 0
    regression_traps: list[str] = Field(default_factory=list)
    edits: list[AnchoredEdit] = Field(default_factory=list)
    reference_diff: str = ""
    hygiene_ok: bool = False
    grounding_ok: bool = False
    fairness_ok: bool = False
    fairness_unstated: list[str] = Field(default_factory=list)
    feature_absent_ok: bool = False
    feature_absent_failed: int = 0
    blind_audit_passed: bool = False
    blind_audit_notes: str = ""
    harbor_lint_ok: bool = False
    harbor_lint_output: str = ""
    nop_reward: float | None = None
    oracle_reward: float | None = None
    first_pass: bool = False
    jury_solve_rate: float | None = None
    jury_solved_count: int = 0
    jury_attempts: int = 0
    jury_rounds: int = 0
    jury_failed_tests: list[str] = Field(default_factory=list)
    jury_attempt_rewards: list[float] = Field(default_factory=list)
    jury_history: list[JuryRoundRecord] = Field(default_factory=list)
    deepen_attempts: int = 0
    mutation_kill_rate: float | None = None
    mutations: list[MutationRecord] = Field(default_factory=list)
    repair_attempts: int = 0
    strengthen_attempts: int = 0
    api_calls: int = 0
    cache_hits: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    est_cost_usd: float = 0.0
    equiv_cost_usd: float = 0.0
    wall_time_sec: float = 0.0
    errors: list[str] = Field(default_factory=list)
    task_dir: str = ""


class LLMUsageStats(BaseModel):
    api_calls: int = 0
    cache_hits: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached_prompt_tokens: int = 0
    cached_completion_tokens: int = 0
    est_cost_usd: float = 0.0
    equiv_cost_usd: float = 0.0
    wall_time_sec: float = 0.0
    models_used: list[str] = Field(default_factory=list)


class FactoryRunState(BaseModel):
    repo_url: str = DEFAULT_REPO_URL
    base_commit: str = DEFAULT_BASE_COMMIT
    license: str = DEFAULT_LICENSE
    seed: int = 1
    llm_model: str = ""
    llm_provider: str = ""
    generator_model: str = ""
    juror_model: str = ""
    coverage_map_path: str = ""
    base_health_passed: bool = False
    pass_to_pass_ids: list[str] = Field(default_factory=list)
    tasks: dict[str, CandidateTask] = Field(default_factory=dict)
    orthogonality_matrix: dict[str, dict[str, float]] = Field(default_factory=dict)
    first_pass_yield: float = 0.0
    diversity_max_similarity: float | None = None
    diversity_mean_similarity: float | None = None
    diversity_pairs: list[dict] = Field(default_factory=list)
    environment_versions: dict[str, str] = Field(default_factory=dict)
    llm_usage: LLMUsageStats = Field(default_factory=LLMUsageStats)
