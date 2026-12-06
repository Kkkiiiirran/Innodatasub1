"""Measure weak-juror difficulty on validated tasks WITHOUT repackaging them.

`task_factory.cli jury` also merges regression traps into pass_to_pass_ids and rewrites the task
package, which would shrink each task's full 2,434-test regression set to <=95 tests. This script
calls `run_solver_jury` directly and only records the jury fields on each task, so the validated
packages (tests/, solution/, instruction.md, task.toml) stay byte-identical.

Usage:
    python scripts/measure_jury_only.py --run-dir runs/click_8_5_1 --k 3
"""

from __future__ import annotations

import argparse
from pathlib import Path

from task_factory.cli import _load_state, _make_llm, _merge_llm_usage, _save_state
from task_factory.config import SlotSpec
from task_factory.jury import run_solver_jury
from task_factory.planner import plan_five_slots


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", default="runs/click_8_5_1")
    parser.add_argument("--repo-path", default="repos/click")
    parser.add_argument("--env-file", default=".env")
    parser.add_argument("--cache-dir", default=".cache")
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    run_dir = Path(args.run_dir)
    state = _load_state(run_dir)
    llm = _make_llm(Path(args.env_file), Path(args.cache_dir) / "llm")
    state.generator_model = llm.settings.generator_model
    state.juror_model = llm.settings.juror_model
    slot_by_id = {s.slot_id: s for s in plan_five_slots(seed=state.seed)}

    def _slot_for(task):
        # The validated tasks were planned with older slot ids; rebuild a slot from the task's own contract.
        if task.slot_id in slot_by_id:
            return slot_by_id[task.slot_id]
        return SlotSpec(
            slot_id=task.slot_id,
            archetype=task.archetype or "",
            category=task.archetype or "",
            target_files=list(task.contract.target_files),
            target_classes=[],
            description=task.contract.title,
            variation_constraints="",
        )

    for slug, task in list(state.tasks.items()):
        if task.nop_reward != 0.0 or task.oracle_reward != 1.0:
            print(f"[measure] Skipping {slug} (did not pass nop/oracle).")
            continue
        if not args.force and task.jury_solve_rate is not None:
            print(f"[measure] {slug} already measured ({task.jury_solved_count}/{task.jury_attempts}).")
            continue

        print(f"[measure] {slug} with {llm.settings.juror_model} (k={args.k})...")
        result = run_solver_jury(
            task=task,
            slot=_slot_for(task),
            llm=llm,
            repo_path=Path(args.repo_path),
            round_idx=0,
            k=args.k,
            baseline_p2p_ids=state.pass_to_pass_ids,
        )
        task.jury_solve_rate = result["solve_rate"]
        task.jury_solved_count = result["solved_count"]
        task.jury_attempts = result["k"]
        task.jury_rounds = 0
        task.jury_failed_tests = result["failed_tests"]
        task.jury_attempt_rewards = result["rewards"]
        _save_state(run_dir, state)
        print(
            f"[measure] {slug}: solved {task.jury_solved_count}/{task.jury_attempts} "
            f"rewards={task.jury_attempt_rewards} traps_found={len(result['regression_traps'])}"
        )

    _merge_llm_usage(state, llm)
    _save_state(run_dir, state)
    print("[measure] done.")


if __name__ == "__main__":
    main()
