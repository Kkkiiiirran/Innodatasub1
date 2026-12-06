"""Machine-readable JSON summaries (summary.json + pipeline_run.json) and static HTML evidence dashboard."""

from __future__ import annotations

import html
import json
from pathlib import Path

from task_factory.config import FactoryRunState


def write_evidence_reports(
    state: FactoryRunState,
    evidence_dir: Path,
) -> tuple[Path, Path]:
    """Write evidence/summary.json, evidence/pipeline_run.json, and evidence/report.html."""
    evidence_dir.mkdir(parents=True, exist_ok=True)
    summary_path = evidence_dir / "summary.json"
    pipeline_run_path = evidence_dir / "pipeline_run.json"
    html_path = evidence_dir / "report.html"

    tasks_list = list(state.tasks.values())
    passed_harbor = sum(
        1 for t in tasks_list if t.harbor_lint_ok and t.nop_reward == 0.0 and t.oracle_reward == 1.0
    )
    first_pass_count = sum(1 for t in tasks_list if t.first_pass)
    first_pass_yield = round(first_pass_count / len(tasks_list), 4) if tasks_list else 0.0
    state.first_pass_yield = first_pass_yield

    avg_kill = (
        round(
            sum(t.mutation_kill_rate or 0.0 for t in tasks_list) / len(tasks_list),
            4,
        )
        if tasks_list
        else 0.0
    )
    fairness_passed = sum(1 for t in tasks_list if t.fairness_ok)
    measured_jury = [t for t in tasks_list if t.jury_solve_rate is not None]
    mean_jury_solve = (
        round(sum(t.jury_solve_rate or 0.0 for t in measured_jury) / len(measured_jury), 4)
        if measured_jury
        else None
    )
    hard_tasks = sum(1 for t in measured_jury if (t.jury_solve_rate or 0.0) <= 0.34)
    avg_p2p_slice = (
        round(sum(t.pass_to_pass_count for t in tasks_list) / len(tasks_list), 1)
        if tasks_list
        else 0.0
    )

    matrix_clean = False
    if state.orthogonality_matrix and len(tasks_list) == len(state.orthogonality_matrix):
        slugs = [t.slug for t in tasks_list]
        matrix_clean = all(
            (state.orthogonality_matrix.get(r, {}).get(c) == (1.0 if r == c else 0.0))
            for r in slugs
            for c in slugs
        )

    total_task_cost = round(sum(t.est_cost_usd for t in tasks_list), 6)
    total_task_equiv = round(sum(t.equiv_cost_usd for t in tasks_list), 6)
    total_task_wall = round(sum(t.wall_time_sec for t in tasks_list), 3)

    payload = {
        "repository": state.repo_url,
        "base_commit": state.base_commit,
        "license": state.license,
        "seed": state.seed,
        "llm_provider": state.llm_provider,
        "llm_model": state.llm_model,
        "generator_model": state.generator_model,
        "juror_model": state.juror_model,
        "environment_versions": state.environment_versions,
        "base_health_passed": state.base_health_passed,
        "llm_usage": state.llm_usage.model_dump(),
        "pass_to_pass_baseline_count": len(state.pass_to_pass_ids),
        "summary": {
            "total_tasks": len(tasks_list),
            "harbor_validated_count": passed_harbor,
            "first_pass_yield": first_pass_yield,
            "fairness_passed_count": fairness_passed,
            "average_p2p_slice_count": avg_p2p_slice,
            "average_mutation_kill_rate": avg_kill,
            "mean_jury_solve_rate": mean_jury_solve,
            "hard_tasks_count": hard_tasks,
            "orthogonality_matrix_clean": matrix_clean,
            "diversity_max_similarity": state.diversity_max_similarity,
            "diversity_mean_similarity": state.diversity_mean_similarity,
            "total_est_cost_usd": total_task_cost or state.llm_usage.est_cost_usd,
            "total_equiv_cost_usd": total_task_equiv or state.llm_usage.equiv_cost_usd,
            "total_wall_time_sec": total_task_wall or state.llm_usage.wall_time_sec,
        },
        "tasks": [
            {
                "slug": t.slug,
                "slot_id": t.slot_id,
                "archetype": t.archetype,
                "behavior_shape": t.behavior_shape or (t.contract.behavior_shape if t.contract else ""),
                "status": t.status.value,
                "title": t.contract.title if t.contract else t.slug,
                "target_files": t.contract.target_files if t.contract else [],
                "public_symbols": t.contract.public_symbols if t.contract else [],
                "fail_to_pass_count": len(t.fail_to_pass),
                "pass_to_pass_count": t.pass_to_pass_count,
                "regression_traps": t.regression_traps,
                "hygiene_ok": t.hygiene_ok,
                "grounding_ok": t.grounding_ok,
                "fairness_ok": t.fairness_ok,
                "fairness_unstated": t.fairness_unstated,
                "feature_absent_ok": t.feature_absent_ok,
                "feature_absent_failed": t.feature_absent_failed,
                "blind_audit_passed": t.blind_audit_passed,
                "blind_audit_notes": t.blind_audit_notes,
                "harbor_lint_ok": t.harbor_lint_ok,
                "nop_reward": t.nop_reward,
                "oracle_reward": t.oracle_reward,
                "first_pass": t.first_pass,
                "jury_solve_rate": t.jury_solve_rate,
                "jury_solved_count": t.jury_solved_count,
                "jury_attempts": t.jury_attempts,
                "jury_rounds": t.jury_rounds,
                "jury_failed_tests": t.jury_failed_tests,
                "jury_attempt_rewards": t.jury_attempt_rewards,
                "jury_history": [r.model_dump() for r in t.jury_history],
                "deepen_attempts": t.deepen_attempts,
                "mutation_kill_rate": t.mutation_kill_rate,
                "repair_attempts": t.repair_attempts,
                "strengthen_attempts": t.strengthen_attempts,
                "api_calls": t.api_calls,
                "cache_hits": t.cache_hits,
                "prompt_tokens": t.prompt_tokens,
                "completion_tokens": t.completion_tokens,
                "est_cost_usd": t.est_cost_usd,
                "equiv_cost_usd": t.equiv_cost_usd,
                "wall_time_sec": t.wall_time_sec,
                "task_dir": t.task_dir,
                "mutations": [m.model_dump() for m in t.mutations],
                "errors": t.errors,
            }
            for t in tasks_list
        ],
        "orthogonality_matrix": state.orthogonality_matrix,
        "diversity_pairs": state.diversity_pairs,
    }
    summary_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    pipeline_run_payload = {
        "repository": state.repo_url,
        "base_commit": state.base_commit,
        "seed": state.seed,
        "generator_model": state.generator_model,
        "juror_model": state.juror_model,
        "environment_versions": state.environment_versions,
        "totals": {
            "total_tasks": len(tasks_list),
            "valid_tasks": passed_harbor,
            "first_pass_yield": first_pass_yield,
            "api_calls": state.llm_usage.api_calls,
            "cache_hits": state.llm_usage.cache_hits,
            "prompt_tokens": state.llm_usage.prompt_tokens,
            "completion_tokens": state.llm_usage.completion_tokens,
            "cached_prompt_tokens": state.llm_usage.cached_prompt_tokens,
            "cached_completion_tokens": state.llm_usage.cached_completion_tokens,
            "est_cost_usd": state.llm_usage.est_cost_usd,
            "equiv_cost_usd": state.llm_usage.equiv_cost_usd,
            "wall_time_sec": total_task_wall or state.llm_usage.wall_time_sec,
            "models_used": state.llm_usage.models_used,
        },
        "tasks": [
            {
                "slug": t.slug,
                "slot_id": t.slot_id,
                "subsystem": t.archetype,
                "behavior_shape": t.behavior_shape or (t.contract.behavior_shape if t.contract else ""),
                "status": t.status.value,
                "first_pass": t.first_pass,
                "repair_attempts": t.repair_attempts,
                "deepen_attempts": t.deepen_attempts,
                "fail_to_pass_count": len(t.fail_to_pass),
                "pass_to_pass_count": t.pass_to_pass_count,
                "jury_solve_rate": t.jury_solve_rate,
                "jury_solved_count": t.jury_solved_count,
                "jury_attempts": t.jury_attempts,
                "mutation_kill_rate": t.mutation_kill_rate,
                "api_calls": t.api_calls,
                "cache_hits": t.cache_hits,
                "prompt_tokens": t.prompt_tokens,
                "completion_tokens": t.completion_tokens,
                "est_cost_usd": t.est_cost_usd,
                "equiv_cost_usd": t.equiv_cost_usd,
                "wall_time_sec": t.wall_time_sec,
            }
            for t in tasks_list
        ],
    }
    pipeline_run_path.write_text(json.dumps(pipeline_run_payload, indent=2), encoding="utf-8")

    # Build self-contained static HTML dashboard covering all 7 rubric dimensions
    rows_html = []
    for t in tasks_list:
        title = html.escape(t.contract.title if t.contract else t.slug)
        bshape = html.escape(t.behavior_shape or (t.contract.behavior_shape if t.contract else "-"))
        symbols = html.escape(", ".join(t.contract.public_symbols) if t.contract else "")
        lint_badge = '<span class="badge ok">PASS</span>' if t.harbor_lint_ok else '<span class="badge fail">FAIL</span>'
        fair_badge = '<span class="badge ok">FAIR</span>' if t.fairness_ok else '<span class="badge warn">WARN</span>'
        nop_badge = f'<span class="badge {"ok" if t.nop_reward == 0.0 else "fail"}">{t.nop_reward}</span>'
        orc_badge = f'<span class="badge {"ok" if t.oracle_reward == 1.0 else "fail"}">{t.oracle_reward}</span>'
        mut_pct = f"{(t.mutation_kill_rate or 0.0) * 100:.0f}%"
        mut_badge = f'<span class="badge {"ok" if (t.mutation_kill_rate or 0.0) >= 0.8 else "warn"}">{mut_pct}</span>'
        if t.jury_solve_rate is None:
            jury_cell = '<span class="badge warn">N/A</span>'
        else:
            j_cls = "ok" if t.jury_solve_rate <= 0.34 else "warn"
            jury_cell = f'<span class="badge {j_cls}">{t.jury_solved_count}/{t.jury_attempts}</span> <small>(r={t.jury_rounds})</small>'
        toks = t.prompt_tokens + t.completion_tokens
        eff_cell = f"{toks:,} tok<br><small>${t.est_cost_usd:.2f} (eq ${t.equiv_cost_usd:.3f}) / {t.wall_time_sec:.0f}s</small>"
        rows_html.append(
            f"""<tr>
                <td><strong>{html.escape(t.slug)}</strong><br><small>{title}</small><br><code>{symbols}</code></td>
                <td>{html.escape(t.archetype)}<br><small>{bshape}</small></td>
                <td>{len(t.fail_to_pass)} / {t.pass_to_pass_count}</td>
                <td>{lint_badge} {fair_badge}</td>
                <td>{nop_badge} / {orc_badge}</td>
                <td>{mut_badge}</td>
                <td>{jury_cell}</td>
                <td>{t.repair_attempts} / {t.strengthen_attempts}</td>
                <td>{eff_cell}</td>
            </tr>"""
        )

    slugs = [t.slug for t in tasks_list]
    matrix_header = "".join(f"<th>{html.escape(s)}</th>" for s in slugs)
    matrix_rows = []
    for r in slugs:
        cells = []
        for c in slugs:
            val = state.orthogonality_matrix.get(r, {}).get(c)
            if val is None:
                cells.append('<td class="m-na">-</td>')
            elif r == c and val == 1.0:
                cells.append('<td class="m-diag">1.0</td>')
            elif r != c and val == 0.0:
                cells.append('<td class="m-zero">0.0</td>')
            else:
                cells.append(f'<td class="m-bad">{val}</td>')
        matrix_rows.append(f"<tr><th>{html.escape(r)}</th>{''.join(cells)}</tr>")

    mut_details = []
    for t in tasks_list:
        items = "".join(
            f"<li><span class='badge {'ok' if m.killed else 'fail'}'>{'KILLED' if m.killed else 'SURVIVED'}</span> "
            f"<code>{html.escape(m.mutant_id)}</code> — {html.escape(m.description)}</li>"
            for m in t.mutations
        )
        jury_items = "".join(
            f"<li>Round {r.round_idx}: solved <strong>{r.solved_count}/{r.k}</strong> "
            f"(rewards={r.rewards}) — {html.escape(r.deepen_mechanism)} "
            f"({'KEPT' if r.deepen_kept else 'DISCARDED'})</li>"
            for r in t.jury_history
        )
        mut_details.append(
            f"<div class='card'><h3>{html.escape(t.slug)}</h3>"
            f"<strong>AST Mutants:</strong><ul>{items or '<li>No mutants generated</li>'}</ul>"
            f"<strong>Jury History:</strong><ul>{jury_items or '<li>Not measured</li>'}</ul></div>"
        )

    div_rows = "".join(
        f"<tr><td>{html.escape(p['a'])} / {html.escape(p['b'])}</td>"
        f"<td>{p['symbols']:.2f}</td><td>{p['p2p']:.2f}</td><td>{p['terms']:.2f}</td>"
        f"<td><strong>{p['similarity']:.2f}</strong></td></tr>"
        for p in state.diversity_pairs
    )
    div_section = (
        f"""<h2>Measured Pairwise Variation (Jaccard Similarity)</h2>
        <table>
          <thead><tr><th>Pair</th><th>Symbols</th><th>P2P Slice</th><th>Spec Terms</th><th>Mean Similarity</th></tr></thead>
          <tbody>{div_rows}</tbody>
        </table>"""
        if div_rows
        else ""
    )

    llm_display = state.llm_model if "/" in state.llm_model else f"{state.llm_provider}/{state.llm_model}"
    jury_kpi = f"{mean_jury_solve * 100:.0f}% ({hard_tasks}/{len(measured_jury)} hard)" if mean_jury_solve is not None else "N/A"
    div_kpi = (
        f"max {state.diversity_max_similarity:.2f} / mean {state.diversity_mean_similarity:.2f}"
        if state.diversity_max_similarity is not None
        else "N/A"
    )
    total_tokens = state.llm_usage.prompt_tokens + state.llm_usage.completion_tokens

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Track 1 Coding Task Factory — 7-Dimension Evidence</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 2rem; background: #0f172a; color: #e2e8f0; }}
  h1, h2, h3 {{ color: #f8fafc; }}
  .meta {{ color: #94a3b8; margin-bottom: 1.5rem; font-size: 0.92rem; line-height: 1.6; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 1rem; margin-bottom: 2rem; }}
  .kpi {{ background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 1rem; }}
  .kpi .val {{ font-size: 1.55rem; font-weight: 700; color: #38bdf8; margin-top: 0.25rem; }}
  table {{ width: 100%; border-collapse: collapse; margin-bottom: 2rem; background: #1e293b; border-radius: 8px; overflow: hidden; }}
  th, td {{ padding: 0.65rem 0.8rem; border-bottom: 1px solid #334155; text-align: left; font-size: 0.88rem; vertical-align: top; }}
  th {{ background: #0b1220; color: #cbd5e1; }}
  code {{ background: #0b1220; padding: 0.15rem 0.35rem; border-radius: 4px; color: #7dd3fc; }}
  .badge {{ padding: 0.18rem 0.48rem; border-radius: 999px; font-weight: 600; font-size: 0.78rem; display: inline-block; }}
  .ok {{ background: #064e3b; color: #6ee7b7; }}
  .warn {{ background: #78350f; color: #fcd34d; }}
  .fail {{ background: #7f1d1d; color: #fca5a5; }}
  .m-diag {{ background: #065f46; color: #a7f3d0; font-weight: 700; text-align: center; }}
  .m-zero {{ background: #1e293b; color: #94a3b8; text-align: center; }}
  .m-bad {{ background: #7f1d1d; color: #fecaca; font-weight: 700; text-align: center; }}
  .m-na {{ color: #64748b; text-align: center; }}
  .grid2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: 1rem; }}
  .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 1rem; }}
  ul {{ padding-left: 1.1rem; }}
  li {{ margin-bottom: 0.4rem; font-size: 0.86rem; }}
</style>
</head>
<body>
  <h1>Track 1 Coding Task Factory — 7-Dimension Evidence Report</h1>
  <div class="meta">
    Repository: <code>{html.escape(state.repo_url)}</code> @ <code>{html.escape(state.base_commit)}</code> (seed={state.seed})<br>
    Generator: <code>{html.escape(state.generator_model or llm_display)}</code>
    | Weak Juror: <code>{html.escape(state.juror_model or 'N/A')}</code>
    | Calls: {state.llm_usage.api_calls} live / {state.llm_usage.cache_hits} cached
    | Tokens: {total_tokens:,} | Spend: ${state.llm_usage.est_cost_usd:.2f} (equiv ${state.llm_usage.equiv_cost_usd:.3f})
  </div>

  <div class="kpis">
    <div class="kpi"><div>Reliability (Validated / 1st-Pass)</div><div class="val">{passed_harbor}/{len(tasks_list)} ({first_pass_yield * 100:.0f}%)</div></div>
    <div class="kpi"><div>Difficulty (Weak Juror)</div><div class="val">{jury_kpi}</div></div>
    <div class="kpi"><div>Variation (Jaccard Overlap)</div><div class="val">{div_kpi}</div></div>
    <div class="kpi"><div>Fairness (Lexical Gate)</div><div class="val">{fairness_passed} / {len(tasks_list)}</div></div>
    <div class="kpi"><div>Regression (Mean P2P Slice)</div><div class="val">{avg_p2p_slice:.0f} / {len(state.pass_to_pass_ids)}</div></div>
    <div class="kpi"><div>Mean AST Mutant Kill</div><div class="val">{avg_kill * 100:.1f}%</div></div>
    <div class="kpi"><div>5x5 Matrix Diagonal</div><div class="val">{"PASS" if matrix_clean else "CHECK"}</div></div>
  </div>

  <h2>Task Validation &amp; 7-Dimension Summary</h2>
  <table>
    <thead>
      <tr>
        <th>Task &amp; Symbols</th><th>Subsystem &times; Shape</th><th>F2P / P2P Slice</th>
        <th>Lint / Fair</th><th>nop / oracle</th><th>AST Mutants</th>
        <th>Weak Juror</th><th>Repairs / Str</th><th>Efficiency</th>
      </tr>
    </thead>
    <tbody>
      {"".join(rows_html)}
    </tbody>
  </table>

  <h2>5x5 Cross-Task Orthogonality Matrix (Patch Row &times; Test Column)</h2>
  <table>
    <thead><tr><th>Patch \\ Tests</th>{matrix_header}</tr></thead>
    <tbody>{"".join(matrix_rows)}</tbody>
  </table>

  {div_section}

  <h2>Diff-Scoped AST Mutation &amp; Jury History</h2>
  <div class="grid2">{"".join(mut_details)}</div>
</body>
</html>
"""
    html_path.write_text(html_doc, encoding="utf-8")
    return summary_path, html_path
