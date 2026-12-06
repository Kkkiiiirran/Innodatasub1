"""Strict deterministic answer parser, grader, and error taxonomy for WarehouseRoute."""

from __future__ import annotations

import re
from typing import Any

HEDGE_RE = re.compile(
    r"\b(?:or|either|maybe|approximately|approx|around|between|possibly)\b",
    re.IGNORECASE,
)


def extract_final_answer(raw_text: str) -> tuple[str | None, str]:
    if not raw_text or not raw_text.strip():
        return None, "empty"
    matches = re.findall(r"FINAL\s+ANSWER\s*:\s*(.+)", raw_text, flags=re.IGNORECASE)
    if matches:
        cand = matches[-1].strip().strip("`*_\"' ")
        cand = re.sub(r"[.\s]+$", "", cand)
        return cand, "final_answer_line"
    boxed = re.findall(r"\\boxed\{([^}]+)\}", raw_text)
    if boxed:
        return boxed[-1].strip(), "boxed_fallback"
    return None, "missing_final_answer"


def normalize_answer(raw_cand: str | None, answer_type: str) -> str | None:
    if raw_cand is None:
        return None
    s = raw_cand.strip()
    if not s or HEDGE_RE.search(s) or "/" in s:
        return None

    # Strip trailing distance/step units
    s = re.sub(r"\s*(?:meters?|m|steps?)\b", "", s, flags=re.IGNORECASE).strip()

    if answer_type == "yes_no":
        up = s.upper().strip(".")
        return "YES" if up in ("YES", "TRUE") else ("NO" if up in ("NO", "FALSE") else None)

    if answer_type == "integer":
        if re.fullmatch(r"[+-]?\d+", s):
            return str(int(s))
        m = re.fullmatch(r"([+-]?\d+)\s*(?:\.\d+)?", s)
        if m and float(s).is_integer():
            return str(int(float(s)))
        return None

    if answer_type == "mcq":
        up = s.upper().strip(". []()")
        if up in ("NONE", "NO BIN", "NO BINS", "ALL REACHABLE"):
            return "NONE"
        m_b = re.fullmatch(r"B-?0*(\d+)", up)
        if m_b:
            return f"B{int(m_b.group(1))}"
        if up in ("N", "NE", "E", "SE", "S", "SW", "W", "NW"):
            return up
        return up

    return s.upper()


def score_response(
    raw_text: str,
    ref_answer: str,
    answer_type: str,
    decoy_answers: list[str] | None = None,
) -> dict[str, Any]:
    cand, parse_src = extract_final_answer(raw_text)
    parsed = normalize_answer(cand, answer_type)
    gold = normalize_answer(ref_answer, answer_type) or ref_answer

    if parsed is None:
        return {"parsed": None, "correct": False, "error_type": "unparsed", "parse_source": parse_src}
    if parsed == gold:
        return {"parsed": parsed, "correct": True, "error_type": "correct", "parse_source": parse_src}

    norm_decoys = {normalize_answer(d, answer_type) or d for d in (decoy_answers or [])}
    if parsed in norm_decoys:
        return {"parsed": parsed, "correct": False, "error_type": "planted_decoy", "parse_source": parse_src}

    err = "wrong"
    if answer_type == "integer":
        try:
            diff = abs(int(parsed) - int(gold))
            if diff <= 1:
                err = "off_by_one"
            elif diff <= max(6, int(0.15 * max(1, abs(int(gold))))):
                err = "near_miss"
        except ValueError:
            pass
    return {"parsed": parsed, "correct": False, "error_type": err, "parse_source": parse_src}
