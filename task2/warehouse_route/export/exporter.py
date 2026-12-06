"""Data-vendor RL environment & SFT worked-solution exporter for WarehouseRoute."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from gen.schema import sha256_file

VERIFIER_TEMPLATE = '''"""Zero-dependency standalone RL reward verifier for WarehouseRoute tasks."""

from __future__ import annotations

import re
from typing import Any

HEDGE_RE = re.compile(
    r"\\b(?:or|either|maybe|approximately|approx|around|between|possibly)\\b",
    re.IGNORECASE,
)


def extract_final_answer(raw_text: str) -> str | None:
    if not raw_text or not raw_text.strip():
        return None
    matches = re.findall(r"FINAL\\s+ANSWER\\s*:\\s*(.+)", raw_text, flags=re.IGNORECASE)
    if matches:
        cand = matches[-1].strip().strip("`*_\\"' ")
        return re.sub(r"[.\\s]+$", "", cand)
    boxed = re.findall(r"\\\\boxed\\{([^}]+)\\}", raw_text)
    if boxed:
        return boxed[-1].strip()
    return None


def normalize_answer(raw_cand: str | None, answer_type: str) -> str | None:
    if raw_cand is None:
        return None
    s = raw_cand.strip()
    if not s or HEDGE_RE.search(s) or "/" in s:
        return None
    s = re.sub(r"\\s*(?:meters?|m|steps?)\\b", "", s, flags=re.IGNORECASE).strip()

    if answer_type == "yes_no":
        up = s.upper().strip(".")
        return "YES" if up in ("YES", "TRUE") else ("NO" if up in ("NO", "FALSE") else None)
    if answer_type == "integer":
        if re.fullmatch(r"[+-]?\\d+", s):
            return str(int(s))
        return None
    if answer_type == "mcq":
        up = s.upper().strip(". []()")
        if up in ("NONE", "NO BIN", "NO BINS", "ALL REACHABLE"):
            return "NONE"
        m_b = re.fullmatch(r"B-?0*(\\d+)", up)
        return f"B{int(m_b.group(1))}" if m_b else up
    return s.upper()


def reward(env: dict[str, Any], output: str, shaped: bool = False) -> float:
    """Compute scalar RL reward in [0.0, 1.0], pinning planted decoys at 0.0 when shaped=True."""
    spec = env.get("reward_spec", env)
    answer_type = spec["answer_type"]
    gold = normalize_answer(str(spec["ref_answer"]), answer_type) or str(spec["ref_answer"])
    parsed = normalize_answer(extract_final_answer(output), answer_type)
    if parsed is None:
        return 0.0
    if parsed == gold:
        return 1.0
    if not shaped:
        return 0.0

    decoys = {normalize_answer(str(d), answer_type) or str(d) for d in spec.get("decoy_answers", [])}
    if parsed in decoys:
        return 0.0

    if answer_type == "integer":
        try:
            diff = abs(int(parsed) - int(gold))
            if diff <= max(6, int(0.15 * max(1, abs(int(gold))))):
                return 0.5
        except ValueError:
            return 0.0
    return 0.0
'''


def _synthesize_worked_solution(task: dict[str, Any]) -> str:
    sk = task["skill"]
    st = task.get("steps", {})
    ans = task["ref_answer"]

    if sk == "shortest_legal_steps":
        body = (
            f"1. Trace legal orthogonal steps from {st.get('start_id')} to {st.get('target_id')}, "
            "avoiding dark racks and red X hazards and following 1-way chevrons.\n"
            f"2. Shortest legal path length is {st.get('legal_steps')} steps (shorter unblocked shortcut {st.get('naive_unconstrained_steps')} is illegal)."
        )
    elif sk == "rotated_compass_exit":
        body = (
            f"1. Nearest legally reachable exit from {st.get('from_id')} is {st.get('nearest_exit')} in {st.get('steps_to_exit')} steps.\n"
            f"2. Adjusting page bearing for the rotated NORTH ORIENTATION ({st.get('north_deg')} deg) yields {ans}."
        )
    elif sk == "scale_distance_m":
        body = (
            f"1. Measure graphic scale bar width relative to grid cells: 1 cell = {st.get('meters_per_cell')} meters.\n"
            f"2. Legal shortest path takes {st.get('legal_steps')} steps -> {st.get('legal_steps')} * {st.get('meters_per_cell')} = {ans} meters."
        )
    elif sk == "multi_stop_feasibility":
        body = (
            f"1. Trace legs {' -> '.join(st.get('waypoints', []))}: step counts {st.get('leg_steps')} totaling {st.get('total_steps')} steps.\n"
            f"2. Total distance {st.get('total_meters')} m vs battery range {st.get('budget_m')} m -> {ans}."
        )
    elif sk == "barrier_impact":
        body = (
            f"1. Block checkpoint {st.get('checkpoint_id')} and recompute legal reachability from ST.\n"
            f"2. Among candidates {st.get('candidate_bins')}, unreachable bin(s): {st.get('unreachable_bins') or ['NONE']} -> {ans}."
        )
    else:
        body = f"1. Evaluate legal floor-plan navigation to obtain {ans}."

    return f"{body}\nFINAL ANSWER: {ans}"


def export_product_pack(tasks_jsonl: str | Path, out_dir: str | Path) -> dict[str, Any]:
    tasks_p = Path(tasks_jsonl)
    out_p = Path(out_dir)
    out_p.mkdir(parents=True, exist_ok=True)
    tasks = [json.loads(l) for l in tasks_p.read_text(encoding="utf-8").splitlines() if l.strip()]

    verifier_path = out_p / "verifier.py"
    verifier_path.write_text(VERIFIER_TEMPLATE, encoding="utf-8")
    ns: dict[str, Any] = {}
    exec(VERIFIER_TEMPLATE, ns)
    reward_fn = ns["reward"]

    envs_rows: list[dict[str, Any]] = []
    sft_rows: list[dict[str, Any]] = []
    for t in tasks:
        env_rec = {
            "task_id": t["task_id"],
            "seed": t["seed"],
            "tier": t["tier"],
            "skill": t["skill"],
            "variant": t["variant"],
            "twin_group": t["twin_group"],
            "prompt": t["question"],
            "image": t["image"],
            "image_sha256": t["image_sha256"],
            "data_sha256": t["data_sha256"],
            "checks_passed": t.get("checks_passed", []),
            "reward_spec": {
                "answer_type": t["answer_type"],
                "ref_answer": t["ref_answer"],
                "decoy_answers": t.get("decoy_answers", []),
            },
        }
        envs_rows.append(env_rec)
        completion = _synthesize_worked_solution(t)
        r_score = reward_fn(env_rec, completion, shaped=False)
        if r_score != 1.0:
            raise ValueError(f"Exported SFT solution failed verifier self-check on {t['task_id']}")
        for d in t.get("decoy_answers", []):
            d_score = reward_fn(env_rec, f"FINAL ANSWER: {d}", shaped=True)
            if d_score != 0.0:
                raise ValueError(f"Planted decoy {d} received shaped reward {d_score} on {t['task_id']}")
        sft_rows.append({
            "task_id": t["task_id"],
            "skill": t["skill"],
            "tier": t["tier"],
            "prompt": t["question"],
            "image": t["image"],
            "completion": completion,
            "ref_answer": t["ref_answer"],
            "verified_reward": r_score,
        })

    envs_p, sft_p = out_p / "envs.jsonl", out_p / "sft.jsonl"
    envs_p.write_text("\n".join(json.dumps(r, ensure_ascii=True) for r in envs_rows) + ("\n" if envs_rows else ""), encoding="utf-8")
    sft_p.write_text("\n".join(json.dumps(r, ensure_ascii=True) for r in sft_rows) + ("\n" if sft_rows else ""), encoding="utf-8")
    manifest = {
        "family": "warehouse_route",
        "envs_count": len(envs_rows),
        "sft_count": len(sft_rows),
        "envs_sha256": sha256_file(str(envs_p)),
        "sft_sha256": sha256_file(str(sft_p)),
        "verifier_sha256": sha256_file(str(verifier_path)),
    }
    (out_p / "MANIFEST.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Export WarehouseRoute RL + SFT sample pack.")
    parser.add_argument("--tasks", required=True)
    parser.add_argument("--out", default="product/sample_pack")
    args = parser.parse_args()
    print(json.dumps(export_product_pack(args.tasks, args.out), indent=2))


if __name__ == "__main__":
    main()
