"""Kaggle Community Benchmarks (kaggle_benchmarks SDK) runner for WarehouseRoute frontier models."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

PREFERRED_FRONTIER_SUBSTRINGS = ("gemini", "claude", "deepseek", "qwen", "gemma")


def _select_frontier_models(available: list[str], max_models: int = 2) -> list[str]:
    chosen: list[str] = []
    for sub in PREFERRED_FRONTIER_SUBSTRINGS:
        for name in available:
            if sub in name.lower() and name not in chosen:
                chosen.append(name)
                break
        if len(chosen) >= max_models:
            break
    return chosen or available[:max_models]


def run_kbench_eval(tasks_jsonl: Path, bundle_root: Path, out_dir: Path, max_models: int = 2, conditions: tuple[str, ...] = ("C0", "C1", "C3"), limit: int | None = None) -> None:
    import kaggle_benchmarks as kbench  # type: ignore
    from PIL import Image

    out_dir.mkdir(parents=True, exist_ok=True)
    resp_jsonl = out_dir / "responses.jsonl"
    tasks = [json.loads(l) for l in tasks_jsonl.read_text(encoding="utf-8").splitlines() if l.strip()]
    if limit is not None:
        tasks = tasks[:limit]

    selected = _select_frontier_models(sorted(list(kbench.llms.keys())), max_models=max_models)
    done: set[tuple[str, str, str]] = set()
    if resp_jsonl.exists():
        for l in resp_jsonl.read_text(encoding="utf-8").splitlines():
            if l.strip():
                r = json.loads(l)
                if r.get("status") == "ok":
                    done.add((r["model"], r["task_id"], r.get("condition", "C1")))

    with open(resp_jsonl, "a", encoding="utf-8") as fout:
        for mname in selected:
            llm = kbench.llms[mname]
            for cond in conditions:
                subset = tasks if cond == "C1" else [t for t in tasks if t["variant"] in ("base", "twin")]
                for t in subset:
                    tid = t["task_id"]
                    if (mname, tid, cond) in done:
                        continue
                    if cond == "C0":
                        ptxt, img = "NOTE: No image is attached (text-only blind test).\n" + t["question"], None
                    elif cond == "C3":
                        ptxt, img = f"{t['c3_state']}\n\nUsing strictly the layout above, answer:\n" + t["question"], None
                    else:
                        ptxt, img = t["question"], Image.open(bundle_root / t["image"]).convert("RGB")
                    raw, fin, status, err = "", "error", "error", ""
                    for attempt in range(3):
                        try:
                            res = llm.prompt(ptxt, image=img, temperature=0) if img is not None else llm.prompt(ptxt, temperature=0)
                            raw = res if isinstance(res, str) else getattr(res, "text", str(res))
                            fin = getattr(res, "finish_reason", "stop") or "stop"
                            status, err = "ok", ""
                            break
                        except Exception as exc:
                            err = f"{type(exc).__name__}: {exc}"
                            time.sleep(2.0 * (attempt + 1))
                    fout.write(json.dumps({"model": mname, "task_id": tid, "condition": cond, "status": status, "response": raw, "finish_reason": fin, "error": err}, ensure_ascii=True) + "\n")
                    fout.flush()
                    if status == "ok":
                        done.add((mname, tid, cond))
    try:
        from eval.report import generate_reports
        generate_reports(tasks_jsonl, resp_jsonl, out_dir)
    except Exception:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Kaggle Benchmarks frontier eval on WarehouseRoute.")
    parser.add_argument("--tasks", required=True)
    parser.add_argument("--bundle-root", default=".")
    parser.add_argument("--out", default="results/pilot")
    parser.add_argument("--max-models", type=int, default=2)
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    run_kbench_eval(Path(args.tasks), Path(args.bundle_root), Path(args.out), max_models=args.max_models, limit=args.limit)


if __name__ == "__main__":
    main()
