"""OpenAI-compatible LLM client with disk caching, role routing, telemetry, jittered backoff, and budget cap."""

from __future__ import annotations

import hashlib
import json
import random
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, TypeVar

from openai import OpenAI
from pydantic import BaseModel

from task_factory.config import (
    LLMProviderEndpoint,
    LLMSettings,
    LLMUsageStats,
    estimate_model_cost,
)

T = TypeVar("T", bound=BaseModel)
LLMRole = Literal["default", "generator", "juror"]


def _ep_key(ep: LLMProviderEndpoint) -> str:
    """Unique id per endpoint+key so each Groq key gets its own client, cooldown and exhaustion state."""
    base = f"{ep.provider_label}:{ep.model}"
    return f"{base}:{ep.key_id}" if ep.key_id else base


class BudgetExceededError(RuntimeError):
    """Raised when FACTORY_BUDGET_USD cap is reached before making a live API call."""


@dataclass(frozen=True)
class UsageSnapshot:
    api_calls: int
    cache_hits: int
    prompt_tokens: int
    completion_tokens: int
    est_cost_usd: float
    equiv_cost_usd: float
    wall_time_sec: float


def extract_json_payload(raw: str) -> str:
    """Strip optional outer markdown code fence and isolate the outermost JSON object."""
    text = raw.strip()
    if text.startswith("```"):
        first_nl = text.find("\n")
        if first_nl != -1:
            inner = text[first_nl + 1 :]
            last_fence = inner.rfind("```")
            if last_fence != -1:
                text = inner[:last_fence].strip()

    try:
        json.loads(text)
        return text
    except json.JSONDecodeError:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        return text[start : end + 1]
    return text


class CachedLLMClient:
    """Resilient OpenAI-compatible client with role routing, disk cache, and telemetry."""

    def __init__(self, settings: LLMSettings, cache_dir: Path) -> None:
        self.settings = settings
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.usage = LLMUsageStats()
        self.call_log: list[dict] = []
        self._recent_tokens: dict[str, list[tuple[float, int]]] = {}
        self._cooldown_until: dict[str, float] = {}
        self._daily_exhausted: set[str] = set()

        default_eps = [
            LLMProviderEndpoint(
                provider_label=settings.provider_label,
                base_url=settings.base_url,
                api_key=settings.api_key,
                model=settings.model,
            ),
            *settings.fallback_providers,
        ]
        self._role_endpoints: dict[LLMRole, list[LLMProviderEndpoint]] = {
            "default": default_eps,
            "generator": settings.generator_endpoints or default_eps,
            "juror": settings.juror_endpoints or default_eps,
        }
        all_eps = [ep for eps in self._role_endpoints.values() for ep in eps]
        self._clients: dict[str, OpenAI] = {}
        self._bedrock_region = "us-east-1"
        for ep in all_eps:
            key = _ep_key(ep)
            if key in self._clients:
                continue
            if ep.provider_label == "bedrock":
                # SigV4 via boto3; no OpenAI client. Region encoded as bedrock:<region>.
                if ep.base_url.startswith("bedrock:"):
                    self._bedrock_region = ep.base_url.split(":", 1)[1] or self._bedrock_region
                continue
            self._clients[key] = OpenAI(
                api_key=ep.api_key,
                base_url=ep.base_url,
                timeout=25.0 if ep.provider_label == "openrouter" else min(settings.timeout_sec, 60),
                max_retries=0,
            )

    def snapshot_usage(self) -> UsageSnapshot:
        return UsageSnapshot(
            api_calls=self.usage.api_calls,
            cache_hits=self.usage.cache_hits,
            prompt_tokens=self.usage.prompt_tokens,
            completion_tokens=self.usage.completion_tokens,
            est_cost_usd=self.usage.est_cost_usd,
            equiv_cost_usd=self.usage.equiv_cost_usd,
            wall_time_sec=self.usage.wall_time_sec,
        )

    def delta_usage(self, snap: UsageSnapshot) -> dict[str, float | int]:
        return {
            "api_calls": self.usage.api_calls - snap.api_calls,
            "cache_hits": self.usage.cache_hits - snap.cache_hits,
            "prompt_tokens": self.usage.prompt_tokens - snap.prompt_tokens,
            "completion_tokens": self.usage.completion_tokens - snap.completion_tokens,
            "est_cost_usd": round(self.usage.est_cost_usd - snap.est_cost_usd, 6),
            "equiv_cost_usd": round(self.usage.equiv_cost_usd - snap.equiv_cost_usd, 6),
            "wall_time_sec": round(self.usage.wall_time_sec - snap.wall_time_sec, 3),
        }

    def endpoints_for(self, role: LLMRole = "default") -> list[LLMProviderEndpoint]:
        return self._role_endpoints.get(role) or self._role_endpoints["default"]

    def _bedrock_complete(
        self,
        *,
        ep: LLMProviderEndpoint,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> tuple[str, int, int, dict[str, str]]:
        """Invoke Amazon Bedrock Converse API. Returns (text, prompt_tokens, completion_tokens, headers)."""
        import boto3

        region = self._bedrock_region
        if ep.base_url.startswith("bedrock:"):
            region = ep.base_url.split(":", 1)[1] or region
        client = boto3.client("bedrock-runtime", region_name=region)
        kwargs: dict = {
            "modelId": ep.model,
            "messages": [{"role": "user", "content": [{"text": user_prompt}]}],
            "inferenceConfig": {
                "maxTokens": max(1, int(max_tokens)),
                "temperature": float(temperature),
            },
        }
        if system_prompt.strip():
            kwargs["system"] = [{"text": system_prompt}]
        resp = client.converse(**kwargs)
        blocks = resp.get("output", {}).get("message", {}).get("content", []) or []
        parts = [b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("text")]
        content = "\n".join(parts).strip()
        usage = resp.get("usage", {}) or {}
        p_toks = int(usage.get("inputTokens") or 0)
        c_toks = int(usage.get("outputTokens") or 0)
        stop = (resp.get("stopReason") or "").lower()
        if stop == "max_tokens":
            raise RuntimeError(f"Output truncated (finish_reason=length, len={len(content)})")
        if not content:
            raise RuntimeError("Bedrock Converse returned empty content")
        return content, p_toks, c_toks, {}

    def _cache_key(
        self,
        system_prompt: str,
        user_prompt: str,
        tag: str,
        role: LLMRole,
        temperature: float,
    ) -> Path:
        eps = self.endpoints_for(role)
        target_model = f"{eps[0].provider_label}/{eps[0].model}" if eps else self.settings.model
        payload = json.dumps(
            {
                "role": role,
                "primary_model": target_model,
                "temperature": temperature,
                "tag": tag,
                "system": system_prompt,
                "user": user_prompt,
            },
            sort_keys=True,
        ).encode("utf-8")
        digest = hashlib.sha256(payload).hexdigest()
        return self.cache_dir / f"{digest}.json"

    def _record_model(self, ep: LLMProviderEndpoint) -> None:
        label = f"{ep.provider_label}/{ep.model}"
        if label not in self.usage.models_used:
            self.usage.models_used.append(label)

    def _check_budget(self) -> None:
        cap = self.settings.budget_usd
        if cap <= 0:
            return
        if self.usage.est_cost_usd >= cap:
            raise BudgetExceededError(
                f"Actual spend ${self.usage.est_cost_usd:.4f} reached FACTORY_BUDGET_USD=${cap:.2f}"
            )
        if self.settings.budget_includes_equiv and self.usage.equiv_cost_usd >= cap:
            raise BudgetExceededError(
                f"Equivalent token budget ${self.usage.equiv_cost_usd:.4f} reached FACTORY_BUDGET_USD=${cap:.2f}"
            )

    def complete_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        tag: str,
        role: LLMRole = "default",
        temperature: float | None = None,
        max_tokens: int | None = None,
        use_cache: bool = True,
        json_mode: bool = False,
    ) -> str:
        eff_temp = self.settings.temperature if temperature is None else float(temperature)
        cache_path = self._cache_key(system_prompt, user_prompt, tag, role, eff_temp)
        if use_cache and cache_path.exists():
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            self.usage.cache_hits += 1
            model_tag = cached.get("provider_model") or cached.get("model") or ""
            if model_tag and model_tag not in self.usage.models_used:
                self.usage.models_used.append(model_tag)
            p_toks = int(cached.get("prompt_tokens") or 0)
            c_toks = int(cached.get("completion_tokens") or 0)
            if p_toks == 0 and c_toks == 0:
                p_toks = max(1, (len(system_prompt) + len(user_prompt)) // 4)
                c_toks = max(1, len(cached.get("content", "")) // 4)
            self.usage.prompt_tokens += p_toks
            self.usage.completion_tokens += c_toks
            self.usage.cached_prompt_tokens += p_toks
            self.usage.cached_completion_tokens += c_toks
            _, eq_cost = estimate_model_cost(model_tag, p_toks, c_toks)
            self.usage.equiv_cost_usd = round(self.usage.equiv_cost_usd + eq_cost, 6)
            self.call_log.append(
                {
                    "tag": tag,
                    "role": role,
                    "model": model_tag,
                    "cached": True,
                    "prompt_tokens": p_toks,
                    "completion_tokens": c_toks,
                    "est_cost_usd": 0.0,
                    "equiv_cost_usd": eq_cost,
                    "wall_time_sec": 0.0,
                }
            )
            return cached["content"]

        self._check_budget()

        endpoints = self.endpoints_for(role)
        est_in_tokens = max(200, (len(system_prompt) + len(user_prompt)) // 3)
        last_err: Exception | None = None

        def _parse_dur(val: str | None) -> float:
            if not val:
                return 0.0
            s = val.strip().lower()
            m = re.match(r"^(?:(\d+)m)?([0-9.]+)(ms|s)$", s)
            if m:
                mins = int(m.group(1) or 0)
                num = float(m.group(2))
                unit = m.group(3)
                return mins * 60.0 + (num / 1000.0 if unit == "ms" else num)
            try:
                return float(s)
            except ValueError:
                return 0.0

        for ep_idx, ep in enumerate(endpoints):
            ep_key = _ep_key(ep)
            if ep_key in self._daily_exhausted:
                continue
            if ep.provider_label == "groq":
                default_max = 4600
            elif ep.provider_label == "openrouter":
                # Keep completion caps modest so low OpenRouter balances don't 402.
                default_max = max(self.settings.max_tokens, 8192)
            else:
                default_max = max(self.settings.max_tokens, 16384)
            eff_max = min(default_max, max_tokens) if max_tokens else default_max
            kwargs: dict = {
                "model": ep.model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": eff_temp,
                "max_tokens": eff_max,
            }
            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            if ep.provider_label == "google-gemini":
                kwargs["reasoning_effort"] = "low"

            for attempt in range(4):
                # Honor header-derived cooldown + sliding-window TPM pacer for Groq free-tier (~8000 TPM)
                if ep.provider_label == "groq":
                    now = time.time()
                    cd_until = self._cooldown_until.get(ep_key, 0.0)
                    if cd_until > now:
                        time.sleep(min(65.0, cd_until - now + 0.5))
                        now = time.time()
                    hist = [item for item in self._recent_tokens.get(ep_key, []) if now - item[0] < 62.0]
                    self._recent_tokens[ep_key] = hist
                    recent_total = sum(tok for _, tok in hist)
                    if hist and (recent_total + est_in_tokens) > 6400:
                        wait_s = max(1.0, min(63.0, hist[0][0] + 62.0 - now))
                        time.sleep(wait_s)
                        now = time.time()
                        self._recent_tokens[ep_key] = [
                            item for item in self._recent_tokens.get(ep_key, []) if now - item[0] < 62.0
                        ]

                t0 = time.monotonic()
                try:
                    if ep.provider_label == "bedrock":
                        content, p_toks, c_toks, hdrs = self._bedrock_complete(
                            ep=ep,
                            system_prompt=system_prompt,
                            user_prompt=user_prompt,
                            temperature=eff_temp,
                            max_tokens=eff_max,
                        )
                    else:
                        client = self._clients[ep_key]
                        raw_resp = client.chat.completions.with_raw_response.create(**kwargs)
                        hdrs = {k.lower(): v for k, v in raw_resp.headers.items()}
                        resp = raw_resp.parse()
                        choice = resp.choices[0]
                        content = choice.message.content or ""
                        if getattr(choice, "finish_reason", None) == "length":
                            # Retry same endpoint with a larger cap before falling over.
                            if attempt < 3 and int(kwargs.get("max_tokens") or 0) < 16000:
                                kwargs["max_tokens"] = min(16000, int(kwargs.get("max_tokens") or 2800) * 2)
                                print(
                                    f"  [llm:{role}] {tag} truncated on {ep.provider_label}/{ep.model}; "
                                    f"retrying with max_tokens={kwargs['max_tokens']}",
                                    flush=True,
                                )
                                continue
                            raise RuntimeError(
                                f"Output truncated (finish_reason=length, len={len(content)})"
                            )
                        p_toks = int(getattr(getattr(resp, "usage", None), "prompt_tokens", 0) or 0)
                        c_toks = int(getattr(getattr(resp, "usage", None), "completion_tokens", 0) or 0)
                    dt = round(time.monotonic() - t0, 3)
                    self.usage.api_calls += 1
                    self.usage.wall_time_sec = round(self.usage.wall_time_sec + dt, 3)
                    self._record_model(ep)
                    model_label = f"{ep.provider_label}/{ep.model}"
                    if p_toks == 0 and c_toks == 0:
                        p_toks = max(1, (len(system_prompt) + len(user_prompt)) // 4)
                        c_toks = max(1, len(content) // 4)
                    self._recent_tokens.setdefault(ep_key, []).append((time.time(), p_toks + c_toks))

                    if ep.provider_label == "groq":
                        rem_tok = hdrs.get("x-ratelimit-remaining-tokens")
                        rst_tok = hdrs.get("x-ratelimit-reset-tokens")
                        if rem_tok is not None and rst_tok:
                            try:
                                if int(rem_tok) < 4200:
                                    reset_s = _parse_dur(rst_tok)
                                    if reset_s > 0.5:
                                        self._cooldown_until[ep_key] = time.time() + min(65.0, reset_s)
                            except ValueError:
                                pass

                    self.usage.prompt_tokens += p_toks
                    self.usage.completion_tokens += c_toks
                    act_cost, eq_cost = estimate_model_cost(model_label, p_toks, c_toks)
                    self.usage.est_cost_usd = round(self.usage.est_cost_usd + act_cost, 6)
                    self.usage.equiv_cost_usd = round(self.usage.equiv_cost_usd + eq_cost, 6)

                    if ep_idx == 0:
                        cache_path.write_text(
                            json.dumps(
                                {
                                    "tag": tag,
                                    "role": role,
                                    "temperature": eff_temp,
                                    "model": ep.model,
                                    "provider_model": model_label,
                                    "prompt_tokens": p_toks,
                                    "completion_tokens": c_toks,
                                    "est_cost_usd": act_cost,
                                    "equiv_cost_usd": eq_cost,
                                    "wall_time_sec": dt,
                                    "content": content,
                                },
                                indent=2,
                            ),
                            encoding="utf-8",
                        )
                    self.call_log.append(
                        {
                            "tag": tag,
                            "role": role,
                            "model": model_label,
                            "cached": False,
                            "prompt_tokens": p_toks,
                            "completion_tokens": c_toks,
                            "est_cost_usd": act_cost,
                            "equiv_cost_usd": eq_cost,
                            "wall_time_sec": dt,
                        }
                    )
                    print(
                        f"  [llm:{role}] {tag} <- {model_label} "
                        f"({p_toks}+{c_toks} tok, {dt:.1f}s)",
                        flush=True,
                    )
                    time.sleep(0.5)
                    return content
                except Exception as exc:
                    dt = round(time.monotonic() - t0, 3)
                    self.usage.wall_time_sec = round(self.usage.wall_time_sec + dt, 3)
                    last_err = exc
                    msg = str(exc).lower()
                    if "reasoning_effort" in msg and "reasoning_effort" in kwargs:
                        kwargs.pop("reasoning_effort", None)
                        continue
                    # Groq often rejects json_object mode with "Failed to validate JSON"
                    # (no "response_format" in the message). Drop the constraint and retry once.
                    if json_mode and (
                        "response_format" in msg
                        or "failed to validate json" in msg
                        or "json_validate_failed" in msg
                    ):
                        if "response_format" in kwargs:
                            kwargs.pop("response_format", None)
                            print(
                                f"  [llm:{role}] {tag} retrying {ep.provider_label}/{ep.model} "
                                f"without json_object mode",
                                flush=True,
                            )
                            continue
                    print(
                        f"  [llm:{role}] {tag} failed on {ep.provider_label}/{ep.model}: "
                        f"{type(exc).__name__}: {str(exc)[:260]}",
                        flush=True,
                    )
                    hard_errors = (
                        "404",
                        "403",
                        "402",
                        "free tier is not available",
                        "does not exist",
                        "not found",
                        "insufficient_quota",
                        "model_not_found",
                        "finish_reason=length",
                        "not available for this account",
                        "accessdenied",
                        "accessdeniedexception",
                        "putusecaseformodelaccess",
                        "requires more credits",
                        "can only afford",
                    )
                    if any(code in msg for code in hard_errors):
                        if any(
                            code in msg
                            for code in (
                                "404",
                                "403",
                                "402",
                                "model_not_found",
                                "free tier",
                                "not available for this account",
                                "accessdenied",
                                "putusecaseformodelaccess",
                                "requires more credits",
                                "can only afford",
                            )
                        ):
                            self._daily_exhausted.add(ep_key)
                        break
                    if "free-models-per-day" in msg:
                        self._daily_exhausted.add(ep_key)
                        break
                    if "tokens per day" in msg or "(tpd)" in msg:
                        retry_tpd = re.search(r"try again in\s+(?:(\d+)m)?([0-9.]+)s", msg)
                        tpd_wait = (
                            int(retry_tpd.group(1) or 0) * 60.0 + float(retry_tpd.group(2) or 0.0)
                            if retry_tpd
                            else 999.0
                        )
                        if tpd_wait <= 75.0 and attempt == 0:
                            time.sleep(tpd_wait + 1.5)
                            continue
                        self._daily_exhausted.add(ep_key)
                        break

                    # Check response headers for retry-after / x-ratelimit-reset-tokens
                    resp_obj = getattr(exc, "response", None)
                    err_hdrs = {k.lower(): v for k, v in getattr(resp_obj, "headers", {}).items()} if resp_obj else {}
                    hdr_wait = max(
                        _parse_dur(err_hdrs.get("retry-after")),
                        _parse_dur(err_hdrs.get("x-ratelimit-reset-tokens")),
                    )

                    is_413 = "413" in msg or "payload too large" in msg or "request too large" in msg
                    if is_413:
                        lim_m = re.search(r"limit\s+(\d+),\s*requested\s+(\d+)", msg)
                        if lim_m and int(lim_m.group(2)) > int(lim_m.group(1)):
                            # Static single-request token limit exceeded; only retry if TPM burst wait applies
                            if int(lim_m.group(2)) > 7200:
                                break
                        if attempt < 2:
                            wait_s = min(63.0, max(12.0, hdr_wait + 1.5))
                            self._cooldown_until[ep_key] = time.time() + wait_s
                            time.sleep(wait_s)
                            continue
                        break

                    is_429 = "429" in msg or "rate" in msg or "too many requests" in msg
                    if is_429 and ep.provider_label == "google-gemini" and attempt >= 1:
                        self._daily_exhausted.add(ep_key)
                        break
                    if attempt < 3:
                        retry_m = re.search(r"try again in\s+(?:(\d+)m)?([0-9.]+)s", msg)
                        parsed_msg_wait = 0.0
                        if retry_m:
                            parsed_msg_wait = int(retry_m.group(1) or 0) * 60.0 + float(retry_m.group(2) or 0.0)
                        best_wait = max(hdr_wait, parsed_msg_wait)
                        if best_wait > 0:
                            wait_s = min(65.0, best_wait + random.uniform(1.0, 2.5))
                        elif is_429 and ep.provider_label == "groq":
                            wait_s = min(62.0, (22.0 * (attempt + 1)) + random.uniform(1.0, 3.0))
                        else:
                            base_delay = (6.0 * (2**attempt)) if is_429 else (1.5 * (2**attempt))
                            wait_s = min(30.0, base_delay + random.uniform(0.3, 2.0))
                        self._cooldown_until[ep_key] = time.time() + wait_s
                        time.sleep(wait_s)

        raise RuntimeError(f"All LLM endpoints failed for role={role!r}, tag={tag!r}: {last_err}")

    def complete_model(
        self,
        *,
        schema: type[T],
        system_prompt: str,
        user_prompt: str,
        tag: str,
        role: LLMRole = "default",
        temperature: float | None = None,
        max_tokens: int | None = None,
        use_cache: bool = True,
    ) -> T:
        raw = self.complete_text(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            tag=tag,
            role=role,
            temperature=temperature,
            max_tokens=max_tokens,
            use_cache=use_cache,
            json_mode=True,
        )
        cleaned = extract_json_payload(raw)
        try:
            return schema.model_validate_json(cleaned)
        except Exception as first_err:
            repair_prompt = (
                f"Fix the following malformed JSON so it strictly matches schema "
                f"{schema.__name__} ({json.dumps(schema.model_json_schema())}). "
                f"Validation error: {first_err}\n\nMalformed payload:\n{raw}"
            )
            repaired_raw = self.complete_text(
                system_prompt="Return ONLY valid JSON matching the schema. No markdown.",
                user_prompt=repair_prompt,
                tag=f"{tag}_json_repair",
                role=role,
                temperature=0.0,
                max_tokens=max_tokens,
                use_cache=use_cache,
                json_mode=True,
            )
            return schema.model_validate_json(extract_json_payload(repaired_raw))
