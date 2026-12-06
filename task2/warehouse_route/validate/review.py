"""Advisory visual legibility review + printable human hand-check sheet for WarehouseRoute."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def review_tasks(tasks_jsonl: str | Path, out_md: str | Path | None = None) -> dict[str, Any]:
    tasks_path = Path(tasks_jsonl)
    records = [json.loads(l) for l in tasks_path.read_text(encoding="utf-8").splitlines() if l.strip()]

    flags: list[dict[str, Any]] = []
    hand_lines = [
        "# WarehouseRoute Human Visual Audit Sheet",
        "",
        "Inspect each CAD floor plan against the deterministic reference answer and planted decoy.",
        "",
    ]

    for rec in records:
        tid = rec["task_id"]
        dp = Path(rec["data_path"])
        if not dp.is_absolute():
            dp = tasks_path.parent.parent / dp
            if not dp.exists():
                dp = Path(rec["data_path"])
        sc = json.loads(dp.read_text(encoding="utf-8")) if dp.exists() else {}

        item_flags: list[str] = []
        if rec.get("variant") == "nuisance_jpeg":
            item_flags.append("check_jpeg_chevron_crispness")
        if rec.get("variant") == "nuisance_rot90":
            item_flags.append("check_rotated_sheet_readability")
        if sc.get("north_deg", 0) != 0 and rec.get("skill") == "rotated_compass_exit":
            item_flags.append("non_zero_compass_rotation_trap")

        if item_flags:
            flags.append({"task_id": tid, "flags": item_flags})

        if rec.get("variant") in ("base", "twin") and len(hand_lines) < 90:
            hand_lines.extend([
                f"## `{tid}` (Tier {rec['tier']} | `{rec['skill']}` | {rec['variant']})",
                f"- **Image:** `{rec['image']}` (grid={sc.get('grid_size')}x{sc.get('grid_size')}, north={sc.get('north_deg')}deg, scale={sc.get('meters_per_cell')}m/cell)",
                f"- **Question:** {rec['question']}",
                f"- **Gold Reference Answer:** `{rec['ref_answer']}`",
                f"- **Planted Decoys:** `{rec.get('decoy_answers', [])}`",
                f"- **Advisory Flags:** `{item_flags or ['none']}`",
                "- [ ] Visually confirmed legible with unique answer",
                "",
            ])

    summary = {"tasks_reviewed": len(records), "flagged_count": len(flags), "flags": flags[:25]}
    if out_md is not None:
        out_p = Path(out_md)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text("\n".join(hand_lines), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Advisory review + hand-check sheet for WarehouseRoute.")
    parser.add_argument("--tasks", required=True)
    parser.add_argument("--out-md", default="evidence/hand_check.md")
    args = parser.parse_args()
    print(json.dumps(review_tasks(args.tasks, args.out_md), indent=2))


if __name__ == "__main__":
    main()
