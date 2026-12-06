"""Offline report generator emitting report.json, report.md, diagnostic plots, and report.html."""

from __future__ import annotations

import argparse
import base64
import csv
import io
import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from eval.baselines import aggregate_metrics
from eval.scoring import score_response

CSV_COLUMNS = [
    "model",
    "task_id",
    "condition",
    "status",
    "parsed",
    "question_type",
    "response",
    "ref_answer",
    "correct",
    "error_type",
    "finish_reason",
    "error",
]


def load_tasks_and_responses(tasks_jsonl: str | Path, responses_jsonl: str | Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    tasks = [json.loads(l) for l in Path(tasks_jsonl).read_text(encoding="utf-8").splitlines() if l.strip()]
    task_map = {t["task_id"]: t for t in tasks}
    scored: list[dict[str, Any]] = []
    for line in Path(responses_jsonl).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        t = task_map.get(row["task_id"])
        if t is None:
            continue
        raw_text = row.get("response", "") or ""
        if row.get("status", "ok") != "ok" or row.get("error"):
            grade = {"parsed": None, "correct": False, "error_type": "api_error", "parse_source": "error"}
        else:
            grade = score_response(raw_text, t["ref_answer"], t["answer_type"], t.get("decoy_answers", []))
        scored.append({
            "model": row["model"],
            "task_id": row["task_id"],
            "condition": row.get("condition", "C1"),
            "status": row.get("status", "ok"),
            "parsed": grade["parsed"],
            "question_type": t["answer_type"],
            "skill": t["skill"],
            "tier": t["tier"],
            "response": raw_text,
            "ref_answer": t["ref_answer"],
            "correct": grade["correct"],
            "error_type": grade["error_type"],
            "finish_reason": row.get("finish_reason", "stop"),
            "error": row.get("error", ""),
        })
    return tasks, scored


def write_responses_csv(rows: list[dict[str, Any]], out_csv: str | Path) -> None:
    out_p = Path(out_csv)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    with open(out_p, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            writer.writerow(r)


def _fig_to_b64(fig: plt.Figure) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("ascii")


def _make_causal_plot(summary: dict[str, Any]) -> str:
    causal = summary.get("causal_by_model", {})
    models = sorted(causal.keys())
    if not models:
        return ""
    c0 = [100.0 * (causal[m].get("c0_blind_acc") or 0.0) for m in models]
    c1 = [100.0 * (causal[m].get("c1_visual_matched_c0_acc") or summary["by_model_condition"].get(f"{m}::C1", {}).get("accuracy", 0.0)) for m in models]
    c3 = [100.0 * (causal[m].get("c3_oracle_text_acc") or 0.0) for m in models]
    prior_pct = 100.0 * summary["prior_baseline"]["overall_prior_accuracy"]

    x = np.arange(len(models))
    w = 0.24
    fig, ax = plt.subplots(figsize=(9, 4.4))
    ax.bar(x - w, c0, w, label="C0 Blind (Text-Only)", color="#94A3B8")
    ax.bar(x, c1, w, label="C1 Visual (Image + Text)", color="#1D4ED8")
    ax.bar(x + w, c3, w, label="C3 Oracle-Perception Text", color="#0F766E")
    ax.axhline(prior_pct, linestyle="--", color="#B91C1C", linewidth=1.4, label=f"Majority Prior ({prior_pct:.1f}%)")
    ax.set_xticks(x)
    ax.set_xticklabels(models, rotation=15, ha="right")
    ax.set_ylabel("Accuracy (%)")
    ax.set_ylim(0, 105)
    ax.set_title("WarehouseRoute Causal Attribution: Blind (C0) vs Visual (C1) vs Oracle-State (C3)")
    ax.legend(loc="upper left", fontsize=8.5)
    ax.grid(axis="y", alpha=0.25)
    return _fig_to_b64(fig)


def generate_reports(tasks_jsonl: str | Path, responses_jsonl: str | Path, out_dir: str | Path) -> dict[str, Any]:
    out_p = Path(out_dir)
    out_p.mkdir(parents=True, exist_ok=True)
    tasks, scored = load_tasks_and_responses(tasks_jsonl, responses_jsonl)
    summary = aggregate_metrics(tasks, scored)
    write_responses_csv(scored, out_p / "responses.csv")
    (out_p / "report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    md = [
        "# WarehouseRoute Evaluation Report",
        "",
        f"- **Tasks loaded:** {len(tasks)}",
        f"- **Scored responses:** {len(scored)}",
        f"- **Majority-Prior Baseline:** {summary['prior_baseline']['overall_prior_accuracy']*100:.1f}%",
        "",
        "## Model x Condition Accuracy",
        "",
        "| Model :: Condition | N | Correct | Accuracy | Errors (decoy / off_by_1 / wrong / unparsed) |",
        "| --- | ---: | ---: | ---: | --- |",
    ]
    for mc, st in sorted(summary["by_model_condition"].items()):
        ec = st["error_counts"]
        err_s = f"{ec.get('planted_decoy',0)} / {ec.get('off_by_one',0)} / {ec.get('wrong',0)} / {ec.get('unparsed',0)}"
        md.append(f"| `{mc}` | {st['n']} | {st['correct']} | {st['accuracy']*100:.1f}% | {err_s} |")

    md.extend(["", "## Causal Perception vs Reasoning & Counterfactual Twins", ""])
    md.append("| Model | C0 Blind | C1 Visual | C3 Oracle | Gain (C1-C0) | Perception Gap (C3-C1) | Twin Pair Acc | Collapse | Nuisance Flip |")
    md.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for m, cs in sorted(summary["causal_by_model"].items()):
        def fmt(val: float | None) -> str:
            return f"{val*100:.1f}%" if val is not None else "n/a"
        md.append(
            f"| `{m}` | {fmt(cs['c0_blind_acc'])} | {fmt(cs['c1_visual_matched_c0_acc'])} | "
            f"{fmt(cs['c3_oracle_text_acc'])} | {fmt(cs['multimodal_gain'])} | "
            f"{fmt(cs['perception_gap_c3_minus_c1'])} | {fmt(cs['twin_pair_accuracy'])} | "
            f"{fmt(cs['twin_collapse_rate'])} | {fmt(cs['nuisance_flip_rate'])} |"
        )
    (out_p / "report.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    plot_b64 = _make_causal_plot(summary)
    plot_img = f'<img src="data:image/png;base64,{plot_b64}" style="max-width:100%;border:1px solid #cbd5e1;"/>' if plot_b64 else ""
    html = f"""<!doctype html><html><head><meta charset="utf-8"><title>WarehouseRoute Diagnostic Report</title>
<style>body{{font-family:system-ui,sans-serif;max-width:1080px;margin:2rem auto;padding:0 1rem;color:#0f172a}}</style></head>
<body><h1>WarehouseRoute Multimodal Evaluation & Causal Attribution</h1>
<p><strong>Tasks:</strong> {len(tasks)} | <strong>Responses:</strong> {len(scored)} |
<strong>Majority-Prior Baseline:</strong> {summary['prior_baseline']['overall_prior_accuracy']*100:.1f}%</p>
{plot_img}<h2>Summary Metrics</h2><pre>{json.dumps(summary, indent=2)}</pre></body></html>"""
    (out_p / "report.html").write_text(html, encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Score WarehouseRoute responses and emit reports.")
    parser.add_argument("--tasks", required=True)
    parser.add_argument("--responses", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    rep = generate_reports(args.tasks, args.responses, args.out)
    print(json.dumps(rep["causal_by_model"], indent=2))


if __name__ == "__main__":
    main()
