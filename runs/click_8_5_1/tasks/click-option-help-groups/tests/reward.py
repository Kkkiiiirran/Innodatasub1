"""Harbor verifier reward calculator with ImportError-safe pytest -rA parsing."""

from __future__ import annotations

import json
import sys
from pathlib import Path

_STATUSES = ("PASSED", "FAILED", "ERROR", "XFAIL", "XPASS", "SKIPPED")


def parse_pytest_report(report_text: str) -> tuple[dict[str, str], set[str]]:
    """Return ({node_id: status}, {collection_error_file})."""
    statuses: dict[str, str] = {}
    error_files: set[str] = set()
    lines = report_text.splitlines()

    # Prefer the `-rA` summary section when present so traceback lines cannot match.
    start_idx = 0
    for idx, line in enumerate(lines):
        if "short test summary info" in line:
            start_idx = idx + 1
            break

    for raw in lines[start_idx:]:
        line = raw.rstrip("\r\n")
        matched_status = None
        for st in _STATUSES:
            prefix = f"{st} "
            if line.startswith(prefix):
                matched_status = st
                rest = line[len(prefix) :].strip()
                break
        if matched_status is None or not rest:
            continue

        if matched_status in ("PASSED", "XFAIL", "XPASS"):
            target = rest
        else:
            if "] - " in rest:
                target = rest[: rest.index("] - ") + 1]
            elif " - " in rest:
                target = rest.split(" - ", 1)[0].strip()
            else:
                target = rest

        if "::" in target:
            prev = statuses.get(target)
            if prev not in ("FAILED", "ERROR"):
                statuses[target] = matched_status
        elif matched_status == "ERROR":
            error_files.add(target.rstrip(":"))

    return statuses, error_files


def evaluate_node_id(
    node_id: str,
    statuses: dict[str, str],
    error_files: set[str],
    allow_param_expansion: bool = True,
) -> str:
    file_part = node_id.split("::", 1)[0]
    if file_part in error_files:
        return "FAILED"
    if node_id in statuses:
        return statuses[node_id]
    if allow_param_expansion:
        prefix = f"{node_id}["
        matches = [st for nid, st in statuses.items() if nid.startswith(prefix)]
        if matches:
            if any(st in ("FAILED", "ERROR") for st in matches):
                return "FAILED"
            if all(st == "PASSED" for st in matches):
                return "PASSED"
    return "MISSING"


def compute_reward(
    report_text: str,
    fail_to_pass: list[str],
    pass_to_pass: list[str],
) -> dict:
    statuses, error_files = parse_pytest_report(report_text)

    f2p_passed: list[str] = []
    f2p_failed: list[str] = []
    for nid in fail_to_pass:
        st = evaluate_node_id(nid, statuses, error_files, allow_param_expansion=True)
        if st == "PASSED":
            f2p_passed.append(nid)
        else:
            f2p_failed.append(f"{nid} ({st})")

    p2p_failed: list[str] = []
    for nid in pass_to_pass:
        st = evaluate_node_id(nid, statuses, error_files, allow_param_expansion=False)
        if st != "PASSED":
            p2p_failed.append(f"{nid} ({st})")

    if not fail_to_pass:
        reward = 0.0
    elif p2p_failed:
        reward = 0.0
    else:
        reward = round(len(f2p_passed) / len(fail_to_pass), 6)

    return {
        "reward": float(reward),
        "f2p_passed": len(f2p_passed),
        "f2p_total": len(fail_to_pass),
        "f2p_failed": f2p_failed,
        "p2p_total": len(pass_to_pass),
        "p2p_failed": p2p_failed[:25],
        "collection_error_files": sorted(error_files),
    }


def main(argv: list[str]) -> int:
    if len(argv) < 5:
        print("Usage: reward.py <pytest.txt> <f2p.json> <p2p.json> <out_dir> [rc]", file=sys.stderr)
        return 2

    pytest_path = Path(argv[1])
    f2p_path = Path(argv[2])
    p2p_path = Path(argv[3])
    out_dir = Path(argv[4])
    out_dir.mkdir(parents=True, exist_ok=True)

    report_text = pytest_path.read_text(encoding="utf-8", errors="replace") if pytest_path.exists() else ""
    fail_to_pass = json.loads(f2p_path.read_text(encoding="utf-8"))
    pass_to_pass = json.loads(p2p_path.read_text(encoding="utf-8"))

    details = compute_reward(report_text, fail_to_pass, pass_to_pass)
    reward_val = float(details["reward"])

    # Harbor validates every value in reward.json as numeric; keep non-numeric details separate.
    (out_dir / "reward.txt").write_text(f"{reward_val}\n", encoding="utf-8")
    (out_dir / "reward.json").write_text(json.dumps({"reward": reward_val}, indent=2) + "\n", encoding="utf-8")
    (out_dir / "details.json").write_text(json.dumps(details, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
