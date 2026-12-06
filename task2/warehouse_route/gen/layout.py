"""Deterministic CAD warehouse floor-plan sampler, question builder, twins, and nuisance specs."""

from __future__ import annotations

import copy
import random
from dataclasses import dataclass
from typing import Any

from gen.schema import (
    ANSWER_TYPES,
    COMPASS_8,
    DIFFICULTY_PROFILES,
    ChevronSpec,
    HazardSpec,
    MarkerSpec,
    WarehouseSceneSpec,
)
from gen.solver import build_nx_grid_graph, solve_independent, solve_primary

VIEWPORT_CX = 620
VIEWPORT_CY = 582


def grid_origin_for(grid_size: int, cell_px: int) -> tuple[int, int]:
    span = grid_size * cell_px
    return VIEWPORT_CX - span // 2, VIEWPORT_CY - span // 2


def cell_center_px(grid_x0: int, grid_y0: int, cell_px: int, row: int, col: int) -> tuple[int, int]:
    return grid_x0 + col * cell_px + cell_px // 2, grid_y0 + row * cell_px + cell_px // 2


@dataclass
class TaskBundle:
    task_id: str
    seed: int
    tier: int
    skill: str
    question: str
    answer_type: str
    ref_answer: str
    params: dict[str, Any]
    steps: dict[str, Any]
    decoy_answers: list[str]
    scene: WarehouseSceneSpec
    variant: str
    twin_group: str
    nuisance_kind: str | None = None


def sample_base_scene(seed: int, tier: int, skill: str) -> WarehouseSceneSpec:
    """Build a realistic structured CAD warehouse floor-plan WarehouseSceneSpec."""
    prof = DIFFICULTY_PROFILES[tier]
    n = prof["grid_size"]
    cell_px = prof["cell_px"]
    gx0, gy0 = grid_origin_for(n, cell_px)

    for attempt in range(80):
        rng = random.Random(seed * 1009 + attempt * 41 + tier * 17)

        # Build structured warehouse rack bays (interior rows/cols leaving perimeter & cross-aisles open)
        racks: set[tuple[int, int]] = set()
        bay_rows = [r for r in range(1, n - 1) if r % 3 != 0]
        bay_cols = [c for c in range(1, n - 1) if c % 3 != 0]
        for r in bay_rows:
            for c in bay_cols:
                # Carve occasional cross-passages to vary maze topology by seed
                if rng.random() < 0.78:
                    racks.add((r, c))
        # Ensure at least ~25-42% rack density without completely sealing corridors
        free_cells = [(r, c) for r in range(n) for c in range(n) if (r, c) not in racks]
        if len(free_cells) < n * 4:
            continue

        # Ensure largest connected open component has >= 85% of free cells (carve any isolated pockets)
        open_set = set(free_cells)
        from collections import deque

        def largest_comp(cells: set[tuple[int, int]]) -> set[tuple[int, int]]:
            seen: set[tuple[int, int]] = set()
            best: set[tuple[int, int]] = set()
            for start in sorted(cells):
                if start in seen:
                    continue
                comp = {start}
                q = deque([start])
                seen.add(start)
                while q:
                    cr, cc = q.popleft()
                    for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                        nxt = (cr + dr, cc + dc)
                        if nxt in cells and nxt not in seen:
                            seen.add(nxt)
                            comp.add(nxt)
                            q.append(nxt)
                if len(comp) > len(best):
                    best = comp
            return best

        main_comp = largest_comp(open_set)
        # Convert small isolated pockets to racks so every aisle is walkable
        for rc in open_set - main_comp:
            racks.add(rc)
        walkable = sorted(main_comp)
        if len(walkable) < max(28, int(n * n * 0.45)):
            continue

        # For barrier_impact, carve a clean 2-entry rack alcove if needed so C1 vs 1 hazard cleanly guards one bin
        alcove_pair: tuple[tuple[int, int], tuple[int, int], tuple[int, int]] | None = None
        if skill == "barrier_impact":
            # Look for a rack cell (r, c) whose 4-neighbors include exactly 2 walkable cells (n1, n2)
            rack_list = sorted(racks)
            rng.shuffle(rack_list)
            for rr, cc in rack_list:
                nbrs = [(rr + dr, cc + dc) for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]
                        if 0 <= rr + dr < n and 0 <= cc + dc < n and (rr + dr, cc + dc) not in racks]
                if len(nbrs) == 2:
                    racks.remove((rr, cc))
                    open_set.add((rr, cc))
                    main_comp = largest_comp(open_set)
                    walkable = sorted(main_comp)
                    alcove_pair = ((rr, cc), nbrs[0], nbrs[1])
                    break

        # Place markers on distinct walkable cells with >= 2 Manhattan distance apart
        perim = [rc for rc in walkable if rc[0] in (0, n - 1) or rc[1] in (0, n - 1)]
        interior = [rc for rc in walkable if rc not in perim]
        if len(perim) < 5 or len(interior) < 6:
            continue

        used_rc: set[tuple[int, int]] = set()
        reserved_gate: tuple[int, int] | None = None
        if alcove_pair is not None:
            used_rc.update(alcove_pair)

        def pick_far(pool: list[tuple[int, int]], min_dist: int = 2) -> tuple[int, int] | None:
            cands = list(pool)
            rng.shuffle(cands)
            for rc in cands:
                if rc in used_rc:
                    continue
                if all(abs(rc[0] - u[0]) + abs(rc[1] - u[1]) >= min_dist for u in used_rc):
                    used_rc.add(rc)
                    return rc
            return None

        st_rc = pick_far([rc for rc in perim if rc[1] <= n // 2] or perim, 2)
        dk_rc = pick_far([rc for rc in perim if rc[1] >= n // 2] or perim, 3)
        e1_rc = pick_far([rc for rc in perim if rc[0] == 0] or perim, 2)
        e2_rc = pick_far([rc for rc in perim if rc[0] == n - 1] or perim, 2)

        if alcove_pair is not None:
            b_alc, c1_rc, reserved_gate = alcove_pair
            if rng.random() < 0.5:
                c1_rc, reserved_gate = reserved_gate, c1_rc
            # Randomly assign which of B1/B2/B3 sits inside the 2-entry bay
            bin_slots = [b_alc, pick_far(interior, 2), pick_far(walkable, 2)]
            rng.shuffle(bin_slots)
            b1_rc, b2_rc, b3_rc = bin_slots[0], bin_slots[1], bin_slots[2]
        else:
            b1_rc = pick_far(interior, 2)
            b2_rc = pick_far(interior, 2)
            b3_rc = pick_far(walkable, 2)
            c1_rc = pick_far(interior, 2)
        if None in (st_rc, dk_rc, e1_rc, e2_rc, b1_rc, b2_rc, b3_rc, c1_rc):
            continue

        markers_raw = [
            ("ST", "start", st_rc),
            ("DK", "dock", dk_rc),
            ("E1", "exit", e1_rc),
            ("E2", "exit", e2_rc),
            ("B1", "bin", b1_rc),
            ("B2", "bin", b2_rc),
            ("B3", "bin", b3_rc),
            ("C1", "checkpoint", c1_rc),
        ]
        if tier >= 2:
            e3_rc = pick_far(perim, 2)
            if e3_rc is not None:
                markers_raw.append(("E3", "exit", e3_rc))

        markers = [
            MarkerSpec(
                marker_id=mid,
                kind=mkind,
                row=rc[0],
                col=rc[1],
                px=cell_center_px(gx0, gy0, cell_px, rc[0], rc[1])[0],
                py=cell_center_px(gx0, gy0, cell_px, rc[0], rc[1])[1],
            )
            for mid, mkind, rc in markers_raw
        ]

        # Candidate open cells for chevrons and hazards (never on markers!)
        avail = [rc for rc in walkable if rc not in used_rc]
        rng.shuffle(avail)

        # Place one-way chevrons preferentially inside straight aisle corridors
        chevrons: list[ChevronSpec] = []
        used_sym: set[tuple[int, int]] = set()
        for r, c in avail:
            if len(chevrons) >= prof["one_way_target"]:
                break
            # Check straight H corridor (top & bottom blocked or boundary) or V corridor
            h_blocked = ((r - 1, c) in racks or r == 0) and ((r + 1, c) in racks or r == n - 1)
            v_blocked = ((r, c - 1) in racks or c == 0) and ((r, c + 1) in racks or c == n - 1)
            if h_blocked:
                d_choice = rng.choice(["E", "W"])
            elif v_blocked:
                d_choice = rng.choice(["N", "S"])
            else:
                # Open intersection: still allow occasional directional lane, avoid adjacent clutter
                if any(abs(r - ur) + abs(c - uc) <= 1 for ur, uc in used_sym):
                    continue
                d_choice = rng.choice(["N", "S", "E", "W"])
            px, py = cell_center_px(gx0, gy0, cell_px, r, c)
            chevrons.append(ChevronSpec(row=r, col=c, direction=d_choice, px=px, py=py))
            used_sym.add((r, c))

        # Place hazard barriers on remaining available cells (and 50% of barrier_impact gates)
        n_haz = rng.randint(prof["min_hazards"], prof["max_hazards"])
        hazards: list[HazardSpec] = []
        h_idx = 1
        if reserved_gate is not None and rng.random() < 0.5:
            gr, gc = reserved_gate
            gpx, gpy = cell_center_px(gx0, gy0, cell_px, gr, gc)
            hazards.append(HazardSpec(hazard_id=f"H-{h_idx}", row=gr, col=gc, px=gpx, py=gpy))
            used_sym.add(reserved_gate)
            h_idx += 1
        for r, c in avail:
            if len(hazards) >= n_haz:
                break
            if (r, c) in used_sym:
                continue
            px, py = cell_center_px(gx0, gy0, cell_px, r, c)
            hazards.append(HazardSpec(hazard_id=f"H-{h_idx}", row=r, col=c, px=px, py=py))
            used_sym.add((r, c))
            h_idx += 1

        if len(hazards) < prof["min_hazards"]:
            continue

        north_deg = rng.choice(prof["north_choices"])
        meters_per_cell = rng.choice([3, 4, 5, 6, 8])

        scene = WarehouseSceneSpec(
            scene_id=f"wr_s{seed}_t{tier}_{skill}",
            seed=seed,
            tier=tier,
            sheet_code=f"CAD-{seed:04d}",
            grid_size=n,
            grid_x0=gx0,
            grid_y0=gy0,
            cell_px=cell_px,
            north_deg=north_deg,
            meters_per_cell=meters_per_cell,
            scale_bar_cells=2,
            scale_ticks=prof["scale_ticks"],
            theme=prof["theme"],
            racks=sorted([r, c] for r, c in racks),
            hazards=hazards,
            chevrons=chevrons,
            markers=markers,
        )
        return scene

    raise RuntimeError(f"Failed to sample clean WarehouseSceneSpec for seed={seed}, tier={tier}")


def build_question_text(skill: str, params: dict[str, Any]) -> str:
    tail = " End your response with one final line exactly in the form: FINAL ANSWER: <value>"
    if skill == "shortest_legal_steps":
        st, tg = params["start_id"], params["target_id"]
        return (
            f"Find the minimum number of orthogonal aisle grid steps from {st} to {tg}. "
            "You cannot enter dark storage racks or red X hazard barriers, and you may enter or leave any one-way chevron cell strictly in the direction its arrow points. "
            "Give only an integer step count (e.g. FINAL ANSWER: 99)."
            + tail
        )
    if skill == "rotated_compass_exit":
        fm = params["from_id"]
        return (
            f"Starting from {fm}, first identify which Emergency Exit (E1, E2, ...) is legally reachable in the fewest orthogonal aisle steps "
            "(avoiding dark racks, red X hazard barriers, and opposing one-way aisle chevrons). "
            "Using the printed NORTH ORIENTATION compass rose (not page-up!), what is the 8-point compass direction (N, NE, E, SE, S, SW, W, NW) from "
            f"{fm} toward that nearest reachable exit? Give one compass code (e.g. FINAL ANSWER: NE)."
            + tail
        )
    if skill == "scale_distance_m":
        st, tg = params["start_id"], params["target_id"]
        return (
            f"Determine the shortest legal AMR path distance in METERS from {st} to {tg}, "
            "obeying dark racks, red X hazard barriers, and one-way aisle chevrons. "
            "Calibrate grid cell size visually against the printed SCALE BAR (METERS) in the right panel. "
            "Give only an integer in meters (e.g. FINAL ANSWER: 999)."
            + tail
        )
    if skill == "multi_stop_feasibility":
        wps = " -> ".join(params["waypoints"])
        b_m = params["budget_m"]
        return (
            f"Can an AMR execute the exact pickup sequence {wps} within a maximum battery range of {b_m} meters, "
            "obeying dark racks, red X hazard barriers, one-way aisle chevrons, and the printed SCALE BAR (METERS)? "
            "Answer YES or NO (e.g. FINAL ANSWER: YES)."
            + tail
        )
    if skill == "barrier_impact":
        chk = params["checkpoint_id"]
        cands = ", ".join(params["candidate_bins"])
        return (
            f"If a new hazard barrier completely closes checkpoint {chk}, which single bin among [{cands}] "
            "would become completely unreachable by any legal route from ST (obeying racks, existing hazards, and one-way aisle chevrons)? "
            "Give the single bin ID (e.g. FINAL ANSWER: B9), or NONE if all remain reachable."
            + tail
        )
    raise ValueError(f"Unknown skill: {skill}")


def _iter_skill_candidates(
    scene: WarehouseSceneSpec,
    skill: str,
    rng: random.Random,
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    cands: list[tuple[dict[str, Any], dict[str, Any]]] = []
    if skill == "shortest_legal_steps":
        for tg in ["DK", "B2", "B1"]:
            p = {"start_id": "ST", "target_id": tg}
            try:
                res = solve_primary(scene, skill, p)
            except ValueError:
                continue
            if res["decoy_answers"] and int(res["answer"]) >= 5:
                cands.append((p, res))
        return cands

    if skill == "rotated_compass_exit":
        for fm in ["ST", "B1", "B2"]:
            p = {"from_id": fm}
            try:
                res = solve_primary(scene, skill, p)
            except ValueError:
                continue
            # Prefer non-zero north_deg traps where page_up != true compass
            if scene.north_deg == 0 or res["decoy_answers"]:
                cands.append((p, res))
        return cands

    if skill == "scale_distance_m":
        for tg in ["DK", "B2", "B1"]:
            p = {"start_id": "ST", "target_id": tg}
            try:
                res = solve_primary(scene, skill, p)
            except ValueError:
                continue
            if int(res["steps"]["legal_steps"]) >= 4:
                cands.append((p, res))
        return cands

    if skill == "multi_stop_feasibility":
        # Choose a clean 4-stop sequence, check twin flips total_m across budget_m later
        wps = ["ST", "B1", "B2", "DK"]
        p_probe = {"waypoints": wps, "budget_m": 9999}
        res_probe = solve_primary(scene, skill, p_probe)
        if res_probe["steps"]["total_steps"] < 999999 and res_probe["steps"]["total_steps"] >= 8:
            # Tentative budget_m; refined cleanly with counterfactual twin
            tot_m = res_probe["steps"]["total_meters"]
            offset = scene.meters_per_cell * rng.choice([-2, 2])
            p = {"waypoints": wps, "budget_m": max(scene.meters_per_cell * 4, tot_m + offset)}
            cands.append((p, solve_primary(scene, skill, p)))
        return cands

    if skill == "barrier_impact":
        p = {"checkpoint_id": "C1", "candidate_bins": ["B1", "B2", "B3"]}
        try:
            res = solve_primary(scene, skill, p)
            cands.append((p, res))
        except ValueError:
            pass
        return cands

    raise ValueError(f"Unknown skill: {skill}")


def _build_counterfactual_twin(
    base_scene: WarehouseSceneSpec,
    skill: str,
    params: dict[str, Any],
    base_answer: str,
    rng: random.Random,
) -> tuple[WarehouseSceneSpec, dict[str, Any], dict[str, Any]] | None:
    """Toggle 1 hazard or flip 1 one-way chevron so answer flips under IDENTICAL question text.

    Returns (twin_scene, twin_res, possibly_updated_params).
    """
    opp = {"N": "S", "S": "N", "E": "W", "W": "E"}

    # Try flipping 1 chevron direction (180 deg)
    ch_indices = list(range(len(base_scene.chevrons)))
    rng.shuffle(ch_indices)
    for idx in ch_indices:
        twin = WarehouseSceneSpec.from_dict(copy.deepcopy(base_scene.to_dict()))
        twin.scene_id = base_scene.scene_id + "_twin"
        twin.chevrons[idx].direction = opp[twin.chevrons[idx].direction]
        try:
            if skill == "multi_stop_feasibility":
                # Re-solve both scenes' raw meters; place budget strictly between them if diff >= 2 cells
                r_b = solve_primary(base_scene, skill, {"waypoints": params["waypoints"], "budget_m": 99999})
                r_t = solve_primary(twin, skill, {"waypoints": params["waypoints"], "budget_m": 99999})
                mb = r_b["steps"]["total_meters"]
                mt = r_t["steps"]["total_meters"]
                if mb < 999999 and mt < 999999 and abs(mb - mt) >= 2 * base_scene.meters_per_cell:
                    mid_budget = ((mb + mt) // (2 * base_scene.meters_per_cell)) * base_scene.meters_per_cell
                    if min(mb, mt) < mid_budget < max(mb, mt):
                        new_p = {"waypoints": params["waypoints"], "budget_m": mid_budget}
                        res_t = solve_primary(twin, skill, new_p)
                        ind_t = solve_independent(twin.to_dict(), skill, new_p)
                        res_b = solve_primary(base_scene, skill, new_p)
                        if res_t["answer"] != res_b["answer"] and res_t["answer"] == ind_t:
                            return twin, res_t, new_p
            else:
                res = solve_primary(twin, skill, params)
                ind = solve_independent(twin.to_dict(), skill, params)
                if res["answer"] != base_answer and res["answer"] == ind:
                    return twin, res, params
        except ValueError:
            continue

    # Try removing 1 hazard barrier
    h_indices = list(range(len(base_scene.hazards)))
    rng.shuffle(h_indices)
    for idx in h_indices:
        if len(base_scene.hazards) <= 1:
            break
        twin = WarehouseSceneSpec.from_dict(copy.deepcopy(base_scene.to_dict()))
        twin.scene_id = base_scene.scene_id + "_twin"
        twin.hazards.pop(idx)
        try:
            if skill == "multi_stop_feasibility":
                r_b = solve_primary(base_scene, skill, {"waypoints": params["waypoints"], "budget_m": 99999})
                r_t = solve_primary(twin, skill, {"waypoints": params["waypoints"], "budget_m": 99999})
                mb = r_b["steps"]["total_meters"]
                mt = r_t["steps"]["total_meters"]
                if mb < 999999 and mt < 999999 and abs(mb - mt) >= 2 * base_scene.meters_per_cell:
                    mid_budget = ((mb + mt) // (2 * base_scene.meters_per_cell)) * base_scene.meters_per_cell
                    if min(mb, mt) < mid_budget < max(mb, mt):
                        new_p = {"waypoints": params["waypoints"], "budget_m": mid_budget}
                        res_t = solve_primary(twin, skill, new_p)
                        ind_t = solve_independent(twin.to_dict(), skill, new_p)
                        res_b = solve_primary(base_scene, skill, new_p)
                        if res_t["answer"] != res_b["answer"] and res_t["answer"] == ind_t:
                            return twin, res_t, new_p
            else:
                res = solve_primary(twin, skill, params)
                ind = solve_independent(twin.to_dict(), skill, params)
                if res["answer"] != base_answer and res["answer"] == ind:
                    return twin, res, params
        except ValueError:
            continue

    # Try adding 1 hazard barrier on a free walkable cell (prioritizing neighbors of markers)
    n = base_scene.grid_size
    occupied = (
        {(r, c) for r, c in base_scene.racks}
        | {(h.row, h.col) for h in base_scene.hazards}
        | {(ch.row, ch.col) for ch in base_scene.chevrons}
        | {(m.row, m.col) for m in base_scene.markers}
    )
    near_markers: list[tuple[int, int]] = []
    other_free: list[tuple[int, int]] = []
    marker_rcs = {(m.row, m.col) for m in base_scene.markers}
    for r in range(n):
        for c in range(n):
            if (r, c) in occupied:
                continue
            if any(abs(r - mr) + abs(c - mc) == 1 for mr, mc in marker_rcs):
                near_markers.append((r, c))
            else:
                other_free.append((r, c))
    rng.shuffle(near_markers)
    rng.shuffle(other_free)
    for r, c in (near_markers + other_free[:16]):
        twin = WarehouseSceneSpec.from_dict(copy.deepcopy(base_scene.to_dict()))
        twin.scene_id = base_scene.scene_id + "_twin"
        px, py = cell_center_px(twin.grid_x0, twin.grid_y0, twin.cell_px, r, c)
        twin.hazards.append(HazardSpec(hazard_id=f"H-{len(twin.hazards) + 1}", row=r, col=c, px=px, py=py))
        try:
            if skill == "multi_stop_feasibility":
                r_b = solve_primary(base_scene, skill, {"waypoints": params["waypoints"], "budget_m": 99999})
                r_t = solve_primary(twin, skill, {"waypoints": params["waypoints"], "budget_m": 99999})
                mb = r_b["steps"]["total_meters"]
                mt = r_t["steps"]["total_meters"]
                if mb < 999999 and mt < 999999 and abs(mb - mt) >= 2 * base_scene.meters_per_cell:
                    mid_budget = ((mb + mt) // (2 * base_scene.meters_per_cell)) * base_scene.meters_per_cell
                    if min(mb, mt) < mid_budget < max(mb, mt):
                        new_p = {"waypoints": params["waypoints"], "budget_m": mid_budget}
                        res_t = solve_primary(twin, skill, new_p)
                        ind_t = solve_independent(twin.to_dict(), skill, new_p)
                        res_b = solve_primary(base_scene, skill, new_p)
                        if res_t["answer"] != res_b["answer"] and res_t["answer"] == ind_t:
                            return twin, res_t, new_p
            else:
                res = solve_primary(twin, skill, params)
                ind = solve_independent(twin.to_dict(), skill, params)
                if res["answer"] != base_answer and res["answer"] == ind:
                    return twin, res, params
        except ValueError:
            continue

    return None


def generate_task_family_bundle(
    seed: int,
    tier: int,
    skill: str,
    include_twin: bool = True,
    nuisance_kind: str | None = None,
) -> list[TaskBundle]:
    """Generate a base task plus optional counterfactual twin and nuisance variant."""
    for offset in range(90):
        cur_seed = seed + offset * 97
        rng = random.Random(cur_seed)
        try:
            scene = sample_base_scene(cur_seed, tier, skill)
            cand_list = _iter_skill_candidates(scene, skill, rng)
        except Exception:
            continue
        if not cand_list:
            continue

        chosen: tuple[dict[str, Any], dict[str, Any], tuple[WarehouseSceneSpec, dict[str, Any]] | None] | None = None
        for params, res in cand_list:
            try:
                ind_ans = solve_independent(scene.to_dict(), skill, params)
            except Exception:
                continue
            if ind_ans != res["answer"]:
                continue

            if include_twin:
                twin_out = _build_counterfactual_twin(scene, skill, params, res["answer"], rng)
                if twin_out is None:
                    continue
                t_scene, t_res, final_params = twin_out
                if final_params != params:
                    params = final_params
                    res = solve_primary(scene, skill, params)
                chosen = (params, res, (t_scene, t_res))
            else:
                chosen = (params, res, None)
            break

        if chosen is None:
            continue
        params, res, twin_pair = chosen
        question = build_question_text(skill, params)
        twin_group = f"wr_{cur_seed}_{skill}_t{tier}"
        base_id = f"{twin_group}_A"

        bundles = [
            TaskBundle(
                task_id=base_id,
                seed=cur_seed,
                tier=tier,
                skill=skill,
                question=question,
                answer_type=ANSWER_TYPES[skill],
                ref_answer=res["answer"],
                params=params,
                steps=res["steps"],
                decoy_answers=res["decoy_answers"],
                scene=scene,
                variant="base",
                twin_group=twin_group,
                nuisance_kind=None,
            )
        ]

        if twin_pair is not None:
            t_scene, t_res = twin_pair
            bundles.append(
                TaskBundle(
                    task_id=f"{twin_group}_B",
                    seed=cur_seed,
                    tier=tier,
                    skill=skill,
                    question=question,
                    answer_type=ANSWER_TYPES[skill],
                    ref_answer=t_res["answer"],
                    params=params,
                    steps=t_res["steps"],
                    decoy_answers=t_res["decoy_answers"],
                    scene=t_scene,
                    variant="twin",
                    twin_group=twin_group,
                    nuisance_kind=None,
                )
            )

        if nuisance_kind is not None:
            n_scene = WarehouseSceneSpec.from_dict(copy.deepcopy(scene.to_dict()))
            n_scene.scene_id = scene.scene_id + f"_{nuisance_kind}"
            if nuisance_kind == "nuisance_theme":
                n_scene.theme = "blueprint_amber"
            bundles.append(
                TaskBundle(
                    task_id=f"{twin_group}_N_{nuisance_kind}",
                    seed=cur_seed,
                    tier=tier,
                    skill=skill,
                    question=question,
                    answer_type=ANSWER_TYPES[skill],
                    ref_answer=res["answer"],
                    params=params,
                    steps=res["steps"],
                    decoy_answers=res["decoy_answers"],
                    scene=n_scene,
                    variant=nuisance_kind,
                    twin_group=twin_group,
                    nuisance_kind=nuisance_kind,
                )
            )
        return bundles

    raise RuntimeError(f"Could not generate valid WarehouseRoute bundle for seed={seed}, tier={tier}, skill={skill}")
