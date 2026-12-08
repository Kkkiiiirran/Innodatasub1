"""Deepen tasks whose current jury solve rate exceeds 1/3."""

from __future__ import annotations

from pathlib import Path

from task_factory.cli import _load_coverage_data, _load_state, _make_llm, _merge_llm_usage, _save_state
from task_factory.config import SlotSpec
from task_factory.gates import build_click_vocab
from task_factory.jury import jury_and_deepen_task
from task_factory.planner import plan_five_slots


def main() -> None:
    run_dir = Path("runs/click_8_5_1")
    repo = Path("repos/click")
    cache = Path(".cache")
    state = _load_state(run_dir)
    llm = _make_llm(Path(".env"), cache / "llm")
    state.generator_model = llm.settings.generator_model
    state.juror_model = llm.settings.juror_model
    cov = _load_coverage_data(cache, force=False)
    vocab = build_click_vocab(repo)
    slot_by_id = {s.slot_id: s for s in plan_five_slots(seed=state.seed)}
    jobs = run_dir / "evidence" / "harbor_jobs"
    tasks_out = run_dir / "tasks"

    for slug, task in list(state.tasks.items()):
        rate = task.jury_solve_rate
        if rate is None or rate <= 0.34:
            print(f"skip {slug} rate={rate}")
            continue
        print(f"deepen {slug} rate={rate}")
        if task.slot_id in slot_by_id:
            slot = slot_by_id[task.slot_id]
        else:
            slot = SlotSpec(
                slot_id=task.slot_id,
                archetype=task.archetype or "",
                category=task.archetype or "",
                target_files=list(task.contract.target_files),
                target_classes=[],
                description=task.contract.title,
                variation_constraints="",
            )
        updated = jury_and_deepen_task(
            task=task,
            slot=slot,
            llm=llm,
            repo_path=repo,
            tasks_out_dir=tasks_out,
            jobs_root=jobs,
            coverage_data=cov,
            baseline_p2p_ids=state.pass_to_pass_ids,
            click_vocab=vocab,
            k=3,
            max_rounds=2,
            solve_threshold=0.34,
        )
        state.tasks[slug] = updated
        _save_state(run_dir, state)
        print(
            f"  -> {updated.jury_solved_count}/{updated.jury_attempts} "
            f"rounds={updated.jury_rounds} deepen={updated.deepen_attempts}"
        )

    _merge_llm_usage(state, llm)
    _save_state(run_dir, state)
    print("done")


if __name__ == "__main__":
    main()
