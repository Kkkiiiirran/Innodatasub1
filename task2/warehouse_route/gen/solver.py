"""Primary (NetworkX) and independent (NumPy BFS matrix) solvers for WarehouseRoute."""

from __future__ import annotations

import math
from collections import deque
from typing import Any

import networkx as nx
import numpy as np

from gen.schema import COMPASS_8, WarehouseSceneSpec

STEP_DIRS = {
    "N": (-1, 0),
    "S": (1, 0),
    "E": (0, 1),
    "W": (0, -1),
}


def compass_bearing_8(
    from_rc: tuple[int, int],
    to_rc: tuple[int, int],
    north_deg: int,
) -> tuple[str, float]:
    """Return (8-way compass sector, angular margin to nearest octant boundary in deg)."""
    dr = to_rc[0] - from_rc[0]
    dc = to_rc[1] - from_rc[1]
    if dr == 0 and dc == 0:
        raise ValueError("Zero displacement for compass bearing")
    page_deg = (math.degrees(math.atan2(dc, -dr)) + 360.0) % 360.0
    true_deg = (page_deg - north_deg + 360.0) % 360.0
    idx = int(((true_deg + 22.5) % 360.0) // 45.0)
    center = idx * 45.0
    diff = abs(((true_deg - center + 180.0) % 360.0) - 180.0)
    boundary_margin = 22.5 - diff
    return COMPASS_8[idx], boundary_margin


def build_nx_grid_graph(
    scene: WarehouseSceneSpec,
    extra_blocked: set[tuple[int, int]] | None = None,
    ignore_hazards: bool = False,
    ignore_chevrons: bool = False,
) -> nx.DiGraph:
    """Build directed walkable aisle graph over WarehouseSceneSpec."""
    n = scene.grid_size
    blocked = {(r, c) for r, c in scene.racks}
    if not ignore_hazards:
        blocked |= {(h.row, h.col) for h in scene.hazards}
    if extra_blocked:
        blocked |= extra_blocked

    chev_map: dict[tuple[int, int], str] = {}
    if not ignore_chevrons:
        chev_map = {(ch.row, ch.col): ch.direction for ch in scene.chevrons}

    g = nx.DiGraph()
    for r in range(n):
        for c in range(n):
            if (r, c) not in blocked:
                g.add_node((r, c))

    for r, c in list(g.nodes):
        u_chev = chev_map.get((r, c))
        for d_name, (dr, dc) in STEP_DIRS.items():
            nr, nc = r + dr, c + dc
            if not (0 <= nr < n and 0 <= nc < n):
                continue
            if (nr, nc) in blocked:
                continue
            if u_chev is not None and d_name != u_chev:
                continue
            v_chev = chev_map.get((nr, nc))
            if v_chev is not None and d_name != v_chev:
                continue
            g.add_edge((r, c), (nr, nc))
    return g


def _bfs_dists(g: nx.DiGraph, start: tuple[int, int]) -> dict[tuple[int, int], int]:
    if start not in g:
        return {}
    dists = {start: 0}
    q: deque[tuple[int, int]] = deque([start])
    while q:
        cur = q.popleft()
        cd = dists[cur]
        for nxt in g.successors(cur):
            if nxt not in dists:
                dists[nxt] = cd + 1
                q.append(nxt)
    return dists


def solve_primary(
    scene: WarehouseSceneSpec,
    skill: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    """Primary NetworkX solver producing gold answer, intermediate steps, and planted decoys."""
    markers = {m.marker_id: m for m in scene.markers}
    g = build_nx_grid_graph(scene)

    if skill == "shortest_legal_steps":
        src_id = params["start_id"]
        tgt_id = params["target_id"]
        src = (markers[src_id].row, markers[src_id].col)
        tgt = (markers[tgt_id].row, markers[tgt_id].col)
        dists = _bfs_dists(g, src)
        if tgt not in dists:
            raise ValueError(f"No legal path from {src_id} to {tgt_id}")
        ans = dists[tgt]

        g_naive = build_nx_grid_graph(scene, ignore_hazards=True, ignore_chevrons=True)
        naive_dists = _bfs_dists(g_naive, src)
        decoys: list[str] = []
        if tgt in naive_dists and naive_dists[tgt] != ans:
            decoys.append(str(naive_dists[tgt]))
        return {
            "answer": str(ans),
            "steps": {
                "start_id": src_id,
                "target_id": tgt_id,
                "legal_steps": ans,
                "naive_unconstrained_steps": naive_dists.get(tgt),
            },
            "decoy_answers": decoys,
        }

    if skill == "rotated_compass_exit":
        from_id = params["from_id"]
        src = (markers[from_id].row, markers[from_id].col)
        dists = _bfs_dists(g, src)
        exits = sorted((m for m in scene.markers if m.kind == "exit"), key=lambda m: m.marker_id)
        reach_exits = [
            (dists[(e.row, e.col)], e)
            for e in exits
            if (e.row, e.col) in dists
        ]
        if not reach_exits:
            raise ValueError(f"No reachable exit from {from_id}")
        reach_exits.sort(key=lambda item: (item[0], item[1].marker_id))
        if len(reach_exits) >= 2 and reach_exits[1][0] - reach_exits[0][0] < 2:
            raise ValueError("Ambiguous nearest exit distance tie/near-tie")

        best_steps, best_exit = reach_exits[0]
        sector, margin = compass_bearing_8(src, (best_exit.row, best_exit.col), scene.north_deg)
        if margin < 6.0:
            raise ValueError(f"Compass bearing near octant boundary (margin={margin:.1f})")
        page_sector, _ = compass_bearing_8(src, (best_exit.row, best_exit.col), 0)
        decoys = [page_sector] if page_sector != sector else []
        return {
            "answer": sector,
            "steps": {
                "from_id": from_id,
                "nearest_exit": best_exit.marker_id,
                "steps_to_exit": best_steps,
                "north_deg": scene.north_deg,
                "page_up_bias_sector": page_sector,
                "true_sector": sector,
            },
            "decoy_answers": decoys,
        }

    if skill == "scale_distance_m":
        src_id = params["start_id"]
        tgt_id = params["target_id"]
        src = (markers[src_id].row, markers[src_id].col)
        tgt = (markers[tgt_id].row, markers[tgt_id].col)
        dists = _bfs_dists(g, src)
        if tgt not in dists:
            raise ValueError(f"No legal path for scale_distance_m from {src_id} to {tgt_id}")
        steps_cnt = dists[tgt]
        ans_m = steps_cnt * scene.meters_per_cell

        g_naive = build_nx_grid_graph(scene, ignore_hazards=True, ignore_chevrons=True)
        naive_steps = _bfs_dists(g_naive, src).get(tgt)
        decoys = []
        if naive_steps is not None and naive_steps != steps_cnt:
            decoys.append(str(naive_steps * scene.meters_per_cell))
        # Wrong bar calibration decoy (e.g. confusing whole bar with 1 cell)
        wrong_scale = steps_cnt * scene.meters_per_cell * scene.scale_bar_cells
        if wrong_scale != ans_m:
            decoys.append(str(wrong_scale))
        return {
            "answer": str(ans_m),
            "steps": {
                "start_id": src_id,
                "target_id": tgt_id,
                "legal_steps": steps_cnt,
                "meters_per_cell": scene.meters_per_cell,
                "total_meters": ans_m,
            },
            "decoy_answers": sorted(set(decoys)),
        }

    if skill == "multi_stop_feasibility":
        route_ids = list(params["waypoints"])
        budget_m = int(params["budget_m"])
        total_steps = 0
        leg_steps: list[int] = []
        for a_id, b_id in zip(route_ids[:-1], route_ids[1:]):
            a = (markers[a_id].row, markers[a_id].col)
            b = (markers[b_id].row, markers[b_id].col)
            d = _bfs_dists(g, a)
            if b not in d:
                total_steps = 999999
                leg_steps.append(-1)
                break
            leg_steps.append(d[b])
            total_steps += d[b]

        total_m = total_steps * scene.meters_per_cell if total_steps < 999999 else 999999
        ok = total_m <= budget_m
        ans = "YES" if ok else "NO"
        return {
            "answer": ans,
            "steps": {
                "waypoints": route_ids,
                "leg_steps": leg_steps,
                "total_steps": total_steps,
                "meters_per_cell": scene.meters_per_cell,
                "total_meters": total_m,
                "budget_m": budget_m,
            },
            "decoy_answers": ["NO" if ok else "YES"],
        }

    if skill == "barrier_impact":
        chk_id = params["checkpoint_id"]
        cands = list(params["candidate_bins"])
        src = (markers["ST"].row, markers["ST"].col)
        base_dists = _bfs_dists(g, src)
        for bid in cands:
            if (markers[bid].row, markers[bid].col) not in base_dists:
                raise ValueError(f"Candidate bin {bid} not initially reachable")

        chk_rc = (markers[chk_id].row, markers[chk_id].col)
        g_cut = build_nx_grid_graph(scene, extra_blocked={chk_rc})
        cut_dists = _bfs_dists(g_cut, src)
        blocked_bins = sorted(
            bid for bid in cands if (markers[bid].row, markers[bid].col) not in cut_dists
        )
        if len(blocked_bins) > 1:
            raise ValueError(f"Ambiguous multiple blocked bins: {blocked_bins}")
        ans = blocked_bins[0] if len(blocked_bins) == 1 else "NONE"
        decoys = [b for b in cands if b != ans]
        return {
            "answer": ans,
            "steps": {
                "checkpoint_id": chk_id,
                "candidate_bins": cands,
                "unreachable_bins": blocked_bins,
            },
            "decoy_answers": decoys,
        }

    raise ValueError(f"Unknown skill: {skill}")


def solve_independent(
    data_dict: dict[str, Any],
    skill: str,
    params: dict[str, Any],
) -> str:
    """Completely independent second solver using NumPy wavefront grid propagation over JSON."""
    n = int(data_dict["grid_size"])
    north_deg = int(data_dict["north_deg"])
    mpc = int(data_dict["meters_per_cell"])

    blocked = np.zeros((n, n), dtype=bool)
    for r, c in data_dict["racks"]:
        blocked[int(r), int(c)] = True
    for h in data_dict["hazards"]:
        blocked[int(h["row"]), int(h["col"])] = True

    chev: dict[tuple[int, int], str] = {
        (int(ch["row"]), int(ch["col"])): ch["direction"] for ch in data_dict["chevrons"]
    }
    markers = {m["marker_id"]: m for m in data_dict["markers"]}

    def wavefront(start_rc: tuple[int, int], extra_block: tuple[int, int] | None = None) -> np.ndarray:
        dist = np.full((n, n), -1, dtype=np.int32)
        sr, sc = start_rc
        if blocked[sr, sc] or extra_block == start_rc:
            return dist
        dist[sr, sc] = 0
        frontier = [(sr, sc)]
        cur_d = 0
        while frontier:
            nxt_frontier: list[tuple[int, int]] = []
            for r, c in frontier:
                uc = chev.get((r, c))
                for dn, (dr, dc) in STEP_DIRS.items():
                    if uc is not None and dn != uc:
                        continue
                    nr, nc = r + dr, c + dc
                    if not (0 <= nr < n and 0 <= nc < n):
                        continue
                    if blocked[nr, nc] or extra_block == (nr, nc):
                        continue
                    vc = chev.get((nr, nc))
                    if vc is not None and dn != vc:
                        continue
                    if dist[nr, nc] == -1:
                        dist[nr, nc] = cur_d + 1
                        nxt_frontier.append((nr, nc))
            frontier = nxt_frontier
            cur_d += 1
        return dist

    if skill == "shortest_legal_steps":
        st = markers[params["start_id"]]
        tg = markers[params["target_id"]]
        d = wavefront((int(st["row"]), int(st["col"])))
        val = int(d[int(tg["row"]), int(tg["col"])])
        if val < 0:
            raise ValueError("Independent solver found no path")
        return str(val)

    if skill == "rotated_compass_exit":
        fm = markers[params["from_id"]]
        f_rc = (int(fm["row"]), int(fm["col"]))
        d = wavefront(f_rc)
        exits = sorted((m for m in data_dict["markers"] if m["kind"] == "exit"), key=lambda x: x["marker_id"])
        reach = [
            (int(d[int(e["row"]), int(e["col"])]), e)
            for e in exits
            if d[int(e["row"]), int(e["col"])] >= 0
        ]
        reach.sort(key=lambda it: (it[0], it[1]["marker_id"]))
        if not reach or (len(reach) >= 2 and reach[1][0] - reach[0][0] < 2):
            raise ValueError("Independent solver exit ambiguity")
        be = reach[0][1]
        sector, margin = compass_bearing_8(f_rc, (int(be["row"]), int(be["col"])), north_deg)
        if margin < 6.0:
            raise ValueError("Independent solver near octant edge")
        return sector

    if skill == "scale_distance_m":
        st = markers[params["start_id"]]
        tg = markers[params["target_id"]]
        d = wavefront((int(st["row"]), int(st["col"])))
        val = int(d[int(tg["row"]), int(tg["col"])])
        if val < 0:
            raise ValueError("Independent solver found no path")
        return str(val * mpc)

    if skill == "multi_stop_feasibility":
        wps = params["waypoints"]
        tot = 0
        for a_id, b_id in zip(wps[:-1], wps[1:]):
            a = markers[a_id]
            b = markers[b_id]
            d = wavefront((int(a["row"]), int(a["col"])))
            v = int(d[int(b["row"]), int(b["col"])])
            if v < 0:
                return "NO"
            tot += v
        return "YES" if tot * mpc <= int(params["budget_m"]) else "NO"

    if skill == "barrier_impact":
        st = markers["ST"]
        chk = markers[params["checkpoint_id"]]
        d_cut = wavefront((int(st["row"]), int(st["col"])), extra_block=(int(chk["row"]), int(chk["col"])))
        hits = sorted(
            bid
            for bid in params["candidate_bins"]
            if d_cut[int(markers[bid]["row"]), int(markers[bid]["col"])] < 0
        )
        if len(hits) > 1:
            raise ValueError("Independent solver ambiguous barrier impact")
        return hits[0] if len(hits) == 1 else "NONE"

    raise ValueError(f"Unknown skill: {skill}")
