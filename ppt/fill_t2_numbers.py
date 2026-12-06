"""Collect the REAL PipingFlow numbers from task2/piping_flow/ into ppt/task2_numbers.json.

Read-only on the pipeline: it only reads files, and writes its scratch report to ppt/_rep_final/.
Run it again whenever the final evaluation (results/final/responses.jsonl) grows:

    python ppt/fill_t2_numbers.py            # writes ppt/task2_numbers.json
    python ppt/build_deck_t2.py --final ...  # rebuilds the deck from it
"""
from __future__ import annotations

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PF = ROOT / "task2" / "piping_flow"
OUT = ROOT / "ppt" / "task2_numbers.json"
REP = ROOT / "ppt" / "_rep_final"

SKILL_ANSWER = {"set": "set of IDs", "yes_no": "yes/no", "integer": "integer", "mcq": "choice"}
FINAL_MODEL = "google:gemini-3.5-flash-lite"


def pct(x):
    return None if x is None else int(round(100 * x))


def rd(p):
    b = Path(p).read_bytes()
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return b.decode("utf-16")
    return b.decode("utf-8-sig", errors="ignore")


def jl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def main():
    tasks = jl(PF / "tasks/final/tasks.jsonl")
    man = json.loads((PF / "tasks/final/manifest.json").read_text(encoding="utf-8"))
    st = json.loads((PF / "evidence/selftest.json").read_text(encoding="utf-8"))
    rb = json.loads(rd(PF / "evidence/rebuild_diff.txt"))
    resp = jl(PF / "results/final/responses.jsonl")
    pilot_n = json.loads((PF / "results/pilot_nemotron/report.json").read_text(encoding="utf-8"))
    pt = rd(PF / "evidence/pytest.txt")

    # ---- score the final responses with the pipeline's own reporter (scratch output only)
    subprocess.run([sys.executable, "-m", "eval.report", "--tasks", "tasks/final/tasks.jsonl", "--responses",
                    "results/final/responses.jsonl", "--out", str(REP)], cwd=PF, check=True, capture_output=True)
    rep = json.loads((REP / "report.json").read_text(encoding="utf-8"))
    bm, cz = rep["by_model_condition"], rep["causal_by_model"].get(FINAL_MODEL, {})

    def cell(c):
        return bm.get(f"{FINAL_MODEL}::{c}")

    c0, c1, c3 = cell("C0"), cell("C1"), cell("C3")
    done = {c: (cell(c) or {}).get("n", 0) for c in ("C0", "C1", "C3")}
    need = {"C0": man["variant_counts"]["base"] + man["variant_counts"]["twin"], "C1": len(tasks),
            "C3": man["variant_counts"]["base"] + man["variant_counts"]["twin"]}
    complete = all(done[c] >= need[c] for c in need)

    # ---- dataset and validity (from the files, not typed in)
    vc = man["variant_counts"]
    allchecks = sum(1 for t in tasks if len(t.get("checks_passed", [])) == 8)
    ans_types = {}
    for t in tasks:
        ans_types.setdefault(t["skill"], t["answer_type"])
    prior = rep["prior_baseline"]["by_skill"]

    skills = {}
    for sk, n in man["skill_counts"].items():
        row = {"answer": SKILL_ANSWER.get(ans_types[sk], ans_types[sk]), "n": n,
               "prior": pct(prior.get(sk, {}).get("prior_accuracy"))}
        for c, cc in (("c0", c0), ("c1", c1), ("c3", c3)):
            v = ((cc or {}).get("by_skill") or {}).get(sk)
            row[c] = pct(v["accuracy"]) if v else None
            row[c + "_n"] = v["n"] if v else 0
        skills[sk] = row

    def tiers(cc):
        bt = (cc or {}).get("by_tier") or {}
        return [pct(bt.get(str(i), {}).get("accuracy")) for i in (1, 2, 3)], [bt.get(str(i), {}).get("n", 0) for i in (1, 2, 3)]

    t1, t1n = tiers(c1)

    # error mix of the picture condition
    ec = dict((c1 or {}).get("error_counts") or {})
    wrong_total = sum(v for k, v in ec.items() if k != "correct") or 1
    errors = {k: pct(v / wrong_total) for k, v in ec.items() if k != "correct"}

    pm = pilot_n["causal_by_model"]
    nemo = next(iter(pm.values()))
    nemo_cc = pilot_n["by_model_condition"]
    api_err = sum(v["error_counts"].get("api_error", 0) for v in nemo_cc.values())

    pytest_line = [l for l in pt.splitlines() if " passed" in l][-1]
    pn = int(pytest_line.split(" passed")[0].split()[-1])
    secs = float(pytest_line.split(" in ")[1].split("s")[0])

    N = {
        "_note": "REAL numbers read from task2/piping_flow by ppt/fill_t2_numbers.py. Do not edit by hand.",
        "status": {"final_eval_complete": complete, "responses_done": done, "tasks": len(tasks)},
        "dataset": {"base": vc["base"], "twin": vc["twin"], "nuisance": vc["nuisance_theme"] + vc["nuisance_jpeg"] + vc["nuisance_border"]},
        "groups": {"sampled": man["requested_base_count"] + man["rejection_funnel"].get("gen_error:RuntimeError", 0),
                   "gen_errors": man["rejection_funnel"].get("gen_error:RuntimeError", 0),
                   "accepted": man["accepted_base_groups"]},
        "validity": {"all_checks": allchecks, "selftest_total": st["total_mutations"], "selftest_caught": st["mutations_caught"],
                     "clean_tasks": st["clean_tasks"], "rebuild_checked": rb["tasks_checked"],
                     "rebuild_identical": rb["tasks_checked"] - rb["data_sha_diffs"] - rb["image_sha_diffs"],
                     "pytest_passed": pn, "pytest_secs": round(secs)},
        "selftest_by_type": {k: [v["caught"], v["total"]] for k, v in st["by_mutation_type"].items()},
        "skills": skills,
        "tiers": {"c1": t1, "n": t1n},
        "model": {
            "name": "Gemini 3.5 Flash-Lite", "short": "Gemini", "id": FINAL_MODEL,
            "c0": pct(cz.get("c0_blind_acc") if cz else (c0 or {}).get("accuracy")),
            "c1": pct((c1 or {}).get("accuracy")), "c3": pct((c3 or {}).get("accuracy")),
            "c0_all": pct((c0 or {}).get("accuracy")), "n_c0": done["C0"], "n_c1": done["C1"], "n_c3": done["C3"],
            "gain": pct(cz.get("multimodal_gain")), "gap": pct(cz.get("perception_gap_c3_minus_c1")),
            "pair": pct(cz.get("twin_pair_accuracy")), "collapse": pct(cz.get("twin_collapse_rate")),
            "flip": pct(cz.get("nuisance_flip_rate")), "pairs_n": cz.get("twin_pairs_n"), "nuis_n": cz.get("nuisance_pairs_n"),
            "sensitivity": pct(cz.get("visual_sensitivity")),
        },
        "prior": pct(rep["prior_baseline"]["overall_prior_accuracy"]),
        "errors": errors,
        "pilot_nemotron": {"api_errors": api_err, "c1": pct(nemo_cc["openrouter:nvidia/nemotron-3.5-super-vl:free::C1"]["accuracy"]),
                           "c1_clean": pct(nemo_cc["openrouter:nvidia/nemotron-3.5-super-vl:free::C1"]["clean_finish_rate"])},
        "cost": {"calls_final": sum(done.values()), "calls_planned": sum(need.values()), "spend_usd": 0},
        "product": {"envs": len(tasks), "sft": len(tasks)},
    }
    OUT.write_text(json.dumps(N, indent=2), encoding="utf-8")
    print("wrote", OUT, "| final eval complete:", complete, done)
    print(json.dumps(N["model"], indent=1))


if __name__ == "__main__":
    main()
