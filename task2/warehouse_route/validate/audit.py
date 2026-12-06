"""Zero-drift automated claims audit recomputing all metrics directly from disk artifacts."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from gen.schema import sha256_file


def audit_package(
    root: str | Path = ".",
    tasks_rel: str = "tasks/final/tasks.jsonl",
    manifest_rel: str = "tasks/final/manifest.json",
    selftest_rel: str = "evidence/selftest.json",
    responses_rel: str = "results/final/responses.jsonl",
    report_rel: str = "results/final/report.json",
    out_txt: str | Path | None = None,
) -> dict[str, Any]:
    root_p = Path(root)
    failures: list[str] = []
    checks_run: dict[str, Any] = {}

    tasks_p = root_p / tasks_rel
    manifest_p = root_p / manifest_rel
    if not tasks_p.exists() or not manifest_p.exists():
        pt, pm = root_p / "tasks/pilot/tasks.jsonl", root_p / "tasks/pilot/manifest.json"
        if pt.exists() and pm.exists():
            tasks_p, manifest_p = pt, pm

    if tasks_p.exists() and manifest_p.exists():
        records = [json.loads(l) for l in tasks_p.read_text(encoding="utf-8").splitlines() if l.strip()]
        manifest = json.loads(manifest_p.read_text(encoding="utf-8"))
        if len(records) != manifest.get("accepted_tasks"):
            failures.append(f"tasks.jsonl count ({len(records)}) != manifest ({manifest.get('accepted_tasks')})")
        hash_mismatches = 0
        for rec in records:
            ip = root_p / rec["image"]
            if not ip.exists() and not str(rec["image"]).startswith("tasks/"):
                ip = tasks_p.parent / rec["image"]
            dp = root_p / rec["data_path"]
            if not dp.exists() and not str(rec["data_path"]).startswith("tasks/"):
                dp = tasks_p.parent / rec["data_path"]
            if not ip.exists() or sha256_file(str(ip)) != rec["image_sha256"]:
                hash_mismatches += 1
            if not dp.exists() or sha256_file(str(dp)) != rec["data_sha256"]:
                hash_mismatches += 1
        if hash_mismatches > 0:
            failures.append(f"SHA-256 tamper mismatch on {hash_mismatches} artifact files")

        by_skill: dict[str, Counter[str]] = {}
        for rec in records:
            if rec["variant"] in ("base", "twin"):
                by_skill.setdefault(rec["skill"], Counter())[str(rec["ref_answer"])] += 1
        prior_rates = {}
        for sk, cnt in by_skill.items():
            tot = sum(cnt.values())
            tv, tc = cnt.most_common(1)[0]
            prior_rates[sk] = {"majority_value": tv, "majority_rate": round(tc / max(1, tot), 4), "n": tot}
        checks_run["dataset"] = {
            "tasks_path": str(tasks_p),
            "record_count": len(records),
            "hash_mismatches": hash_mismatches,
            "variant_counts": dict(Counter(r["variant"] for r in records)),
            "skill_counts": dict(Counter(r["skill"] for r in records)),
            "tier_counts": dict(Counter(r["tier"] for r in records)),
            "prior_rates": prior_rates,
        }
    else:
        failures.append("Missing both tasks/final and tasks/pilot artifacts")

    st_p = root_p / selftest_rel
    if st_p.exists():
        st = json.loads(st_p.read_text(encoding="utf-8"))
        if st.get("clean_witness_agreed") != st.get("clean_tasks"):
            failures.append("Selftest clean witness agreement < 100%")
        if st.get("mutations_caught") != st.get("total_mutations"):
            failures.append(f"Selftest caught {st.get('mutations_caught')}/{st.get('total_mutations')}")
        checks_run["selftest"] = st
    else:
        failures.append(f"Missing selftest artifact: {st_p}")

    resp_p, rep_p = root_p / responses_rel, root_p / report_rel
    if not resp_p.exists() and (root_p / "results/pilot/responses.jsonl").exists():
        resp_p, rep_p = root_p / "results/pilot/responses.jsonl", root_p / "results/pilot/report.json"

    if resp_p.exists() and rep_p.exists():
        from eval.report import load_tasks_and_responses
        _, scored_resps = load_tasks_and_responses(tasks_p, resp_p)
        rep = json.loads(rep_p.read_text(encoding="utf-8"))
        recomputed: dict[str, dict[str, Any]] = {}
        for row in scored_resps:
            key = f"{row['model']}::{row['condition']}"
            recomputed.setdefault(key, {"n": 0, "correct": 0})
            recomputed[key]["n"] += 1
            recomputed[key]["correct"] += int(bool(row.get("correct")))
        for k, v in recomputed.items():
            v["acc"] = round(v["correct"] / max(1, v["n"]), 4)
        rep_sum = rep.get("by_model_condition", {})
        for k, stats in recomputed.items():
            if k in rep_sum:
                if abs(stats["acc"] - rep_sum[k]["accuracy"]) > 1e-4 or stats["n"] != rep_sum[k]["n"]:
                    failures.append(f"Report drift on {k}: disk={stats} vs report={rep_sum[k]}")
        checks_run["eval_audit"] = {"responses_count": len(scored_resps), "recomputed": recomputed}

    res = {"passed": len(failures) == 0, "failures": failures, "checks": checks_run}
    if out_txt is not None:
        out_p = root_p / out_txt if not Path(out_txt).is_absolute() else Path(out_txt)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(
            f"AUDIT PASSED: {res['passed']}\nFAILURES: {failures}\n{json.dumps(checks_run, indent=2)}",
            encoding="utf-8",
        )
    return res


def main() -> None:
    parser = argparse.ArgumentParser(description="Run zero-drift claims audit over WarehouseRoute.")
    parser.add_argument("--root", default=".")
    parser.add_argument("--out", default="evidence/audit.txt")
    args = parser.parse_args()
    res = audit_package(root=args.root, out_txt=args.out)
    print(json.dumps(res, indent=2))
    if not res["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
