"""Offline prior baseline, C0/C1/C3 causal attribution, twin pair metrics, and nuisance flip analysis."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from eval.scoring import normalize_answer


def compute_majority_prior(records: list[dict[str, Any]]) -> dict[str, Any]:
    eval_recs = [r for r in records if r.get("variant") in ("base", "twin")] or records
    by_skill: dict[str, Counter[str]] = defaultdict(Counter)
    for r in eval_recs:
        ans = normalize_answer(str(r["ref_answer"]), r["answer_type"]) or str(r["ref_answer"])
        by_skill[r["skill"]][ans] += 1

    per_skill: dict[str, Any] = {}
    tot_correct, tot_n = 0, 0
    for sk, cnt in sorted(by_skill.items()):
        n = sum(cnt.values())
        maj_val, maj_c = cnt.most_common(1)[0]
        per_skill[sk] = {
            "n": n,
            "unique_answers": len(cnt),
            "majority_answer": maj_val,
            "prior_accuracy": round(maj_c / max(1, n), 4),
        }
        tot_correct += maj_c
        tot_n += n
    return {"overall_prior_accuracy": round(tot_correct / max(1, tot_n), 4), "n": tot_n, "by_skill": per_skill}


def aggregate_metrics(records: list[dict[str, Any]], responses: list[dict[str, Any]]) -> dict[str, Any]:
    task_map = {r["task_id"]: r for r in records}
    by_mc: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_skill: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    by_tier: dict[str, dict[int, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    err_tax: dict[str, Counter[str]] = defaultdict(Counter)

    for row in responses:
        mc = f"{row['model']}::{row['condition']}"
        by_mc[mc].append(row)
        t = task_map.get(row["task_id"], {})
        by_skill[mc][t.get("skill", row.get("skill", "unknown"))].append(row)
        by_tier[mc][int(t.get("tier", row.get("tier", 0)))].append(row)
        err_tax[mc][row.get("error_type", "wrong")] += 1

    mc_summary: dict[str, Any] = {}
    for mc, rows in sorted(by_mc.items()):
        n = len(rows)
        corr = sum(1 for r in rows if r.get("correct"))
        fin_ok = sum(1 for r in rows if r.get("finish_reason") in ("stop", "end_turn", "STOP", "completed", None))
        mc_summary[mc] = {
            "n": n,
            "correct": corr,
            "accuracy": round(corr / max(1, n), 4),
            "error_counts": dict(err_tax[mc]),
            "clean_finish_rate": round(fin_ok / max(1, n), 4),
            "by_skill": {
                sk: {
                    "n": len(sr),
                    "correct": sum(1 for x in sr if x.get("correct")),
                    "accuracy": round(sum(1 for x in sr if x.get("correct")) / max(1, len(sr)), 4),
                }
                for sk, sr in sorted(by_skill[mc].items())
            },
            "by_tier": {
                str(tr): {
                    "n": len(tr_r),
                    "correct": sum(1 for x in tr_r if x.get("correct")),
                    "accuracy": round(sum(1 for x in tr_r if x.get("correct")) / max(1, len(tr_r)), 4),
                }
                for tr, tr_r in sorted(by_tier[mc].items())
            },
        }

    models = sorted({r["model"] for r in responses})
    causal_by_model: dict[str, Any] = {}
    for m in models:
        c0 = {r["task_id"]: r for r in by_mc.get(f"{m}::C0", [])}
        c1 = {r["task_id"]: r for r in by_mc.get(f"{m}::C1", [])}
        c3 = {r["task_id"]: r for r in by_mc.get(f"{m}::C3", [])}

        m01 = sorted(set(c0) & set(c1))
        c0_acc = round(sum(1 for t in m01 if c0[t]["correct"]) / len(m01), 4) if m01 else None
        c1_01 = round(sum(1 for t in m01 if c1[t]["correct"]) / len(m01), 4) if m01 else None
        gain = round(c1_01 - c0_acc, 4) if (c1_01 is not None and c0_acc is not None) else None

        m13 = sorted(set(c1) & set(c3))
        c1_13 = round(sum(1 for t in m13 if c1[t]["correct"]) / len(m13), 4) if m13 else None
        c3_acc = round(sum(1 for t in m13 if c3[t]["correct"]) / len(m13), 4) if m13 else None
        pgap = round(c3_acc - c1_13, 4) if (c3_acc is not None and c1_13 is not None) else None
        rgap = round(1.0 - c3_acc, 4) if c3_acc is not None else None

        twins: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
        base_g: dict[str, dict[str, Any]] = {}
        nuis_p: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for tid, row in c1.items():
            rec = task_map.get(tid)
            if not rec:
                continue
            if rec["variant"] in ("base", "twin"):
                twins[rec["twin_group"]][rec["variant"]] = row
                if rec["variant"] == "base":
                    base_g[rec["twin_group"]] = row
        for tid, row in c1.items():
            rec = task_map.get(tid)
            if rec and rec["variant"].startswith("nuisance") and rec["twin_group"] in base_g:
                nuis_p.append((base_g[rec["twin_group"]], row))

        tc = [v for v in twins.values() if "base" in v and "twin" in v]
        pair_acc = round(sum(1 for p in tc if p["base"]["correct"] and p["twin"]["correct"]) / len(tc), 4) if tc else None
        collapse = round(sum(1 for p in tc if p["base"].get("parsed") is not None and p["base"].get("parsed") == p["twin"].get("parsed")) / len(tc), 4) if tc else None
        vis_sens = round(sum(1 for p in tc if p["base"].get("parsed") != p["twin"].get("parsed")) / len(tc), 4) if tc else None
        n_flip = round(sum(1 for b, n in nuis_p if b.get("parsed") != n.get("parsed")) / len(nuis_p), 4) if nuis_p else None

        low_r, high_r = by_mc.get(f"{m}::C1_lowres", []), by_mc.get(f"{m}::C1_highres", [])
        res_ab = (
            {
                "lowres_acc": round(sum(1 for r in low_r if r["correct"]) / len(low_r), 4),
                "highres_acc": round(sum(1 for r in high_r if r["correct"]) / len(high_r), 4),
                "n_low": len(low_r),
                "n_high": len(high_r),
            }
            if (low_r and high_r)
            else None
        )

        causal_by_model[m] = {
            "matched_c0_c1_n": len(m01),
            "c0_blind_acc": c0_acc,
            "c1_visual_matched_c0_acc": c1_01,
            "multimodal_gain": gain,
            "matched_c1_c3_n": len(m13),
            "c1_visual_matched_c3_acc": c1_13,
            "c3_oracle_text_acc": c3_acc,
            "perception_gap_c3_minus_c1": pgap,
            "reasoning_gap_1_minus_c3": rgap,
            "twin_pairs_n": len(tc),
            "twin_pair_accuracy": pair_acc,
            "twin_collapse_rate": collapse,
            "visual_sensitivity": vis_sens,
            "nuisance_pairs_n": len(nuis_p),
            "nuisance_flip_rate": n_flip,
            "resolution_ablation": res_ab,
        }

    return {"prior_baseline": compute_majority_prior(records), "by_model_condition": mc_summary, "causal_by_model": causal_by_model}
