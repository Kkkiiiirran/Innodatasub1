"""Zero-JSON pixel-only CAD floor-plan reconstruction witness for WarehouseRoute.

Reads ONLY the rendered PNG pixels (plus public question parameters) and reconstructs:
  - Normalized 1600x1200 canvas (handling outer borders and 90/180/270 sheet rotations)
  - Aisle grid origin, cell spacing, and grid dimension (8/10/12) from CAD gridlines
  - Rotated North orientation (0/90/180/270 deg) from compass arrowhead pixel mass
  - Graphic scale bar width & printed meter ticks -> meters_per_cell
  - Every cell state: rack (corner fill), marker badge + OCR label, symmetric hazard X-cone,
    directional 1-way chevron (centroid vector opposite tip), or open aisle
Then solves all 5 WarehouseRoute skills directly on the pixel-reconstructed NetworkX DiGraph.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache
import math
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
from PIL import Image

from gen.schema import COMPASS_8

ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-"
CANONICAL_W = 1600
CANONICAL_H = 1200
STEP_DIRS = {"N": (-1, 0), "S": (1, 0), "E": (0, 1), "W": (0, -1)}


@dataclass
class PixelWarehouse:
    grid_size: int
    grid_x0: int
    grid_y0: int
    cell_px: int
    north_deg: int
    meters_per_cell: int
    racks: set[tuple[int, int]]
    hazards: set[tuple[int, int]]
    chevrons: dict[tuple[int, int], str]
    markers: dict[str, tuple[int, int]]
    graph: nx.DiGraph = field(default_factory=nx.DiGraph)


@lru_cache(maxsize=1)
def _glyph_templates() -> dict[str, list[np.ndarray]]:
    templates: dict[str, list[np.ndarray]] = {}
    fig = plt.figure(figsize=(1.0, 1.0), dpi=100, facecolor="#FFFFFF")
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0], facecolor="#FFFFFF")
    for ch in ALPHABET:
        variants: list[np.ndarray] = []
        for fs in (10.5, 11.5):
            ax.clear()
            ax.set_xlim(0, 100)
            ax.set_ylim(100, 0)
            ax.set_axis_off()
            ax.text(
                50,
                50,
                ch,
                fontsize=fs,
                fontweight="bold",
                fontfamily="DejaVu Sans Mono",
                color="#000000",
                va="center",
                ha="center",
            )
            fig.canvas.draw()
            buf = np.asarray(fig.canvas.buffer_rgba())[..., :3]
            gray = 0.299 * buf[..., 0] + 0.587 * buf[..., 1] + 0.114 * buf[..., 2]
            mask = gray < 180
            ys, xs = np.where(mask)
            if len(ys) == 0:
                continue
            crop = 255.0 - gray[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
            pil = Image.fromarray(crop.astype(np.uint8)).resize((14, 18), Image.Resampling.BICUBIC)
            arr = np.asarray(pil, dtype=np.float32)
            arr = arr - float(np.mean(arr))
            nrm = float(np.linalg.norm(arr))
            if nrm > 0:
                arr = arr / nrm
            variants.append(arr)
        if variants:
            templates[ch] = variants
    plt.close(fig)
    return templates


def _decode_line_crop(gray_patch: np.ndarray, allowed_chars: str | None = None) -> str:
    templates = _glyph_templates()
    cand_chars = allowed_chars if allowed_chars is not None else ALPHABET
    inv = 255.0 - gray_patch.astype(np.float32)
    ink = gray_patch < 110
    if not np.any(ink):
        ink = gray_patch < 150
    if not np.any(ink):
        return ""

    ys, xs = np.where(ink)
    ink_trim = ink[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    inv_trim = inv[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    line_h = ink_trim.shape[0]

    col_has = np.any(ink_trim, axis=0)
    raw_spans: list[tuple[int, int]] = []
    in_span, start = False, 0
    for idx, flag in enumerate(col_has):
        if flag and not in_span:
            start, in_span = idx, True
        elif not flag and in_span:
            raw_spans.append((start, idx))
            in_span = False
    if in_span:
        raw_spans.append((start, len(col_has)))

    max_single_w = max(9, int(round(line_h * 0.92)))
    spans: list[tuple[int, int]] = []
    queue = list(raw_spans)
    while queue:
        a, b = queue.pop(0)
        w = b - a
        if w > max_single_w and w >= 10:
            col_counts = np.sum(inv_trim[:, a:b], axis=0)
            lo = max(2, int(w * 0.30))
            hi = min(w - 2, int(w * 0.72))
            if hi > lo:
                split_rel = lo + int(np.argmin(col_counts[lo:hi]))
                queue.insert(0, (a + split_rel, b))
                queue.insert(0, (a, a + split_rel))
                continue
        spans.append((a, b))

    if not spans:
        return ""

    est_pitch = max(6.0, float(np.median([b - a for a, b in spans])) * 1.1)
    chars: list[str] = []
    prev_end: int | None = None
    for a, b in spans:
        if prev_end is not None and (a - prev_end) > max(4.0, est_pitch * 0.58):
            chars.append(" ")
        sub_ink = ink_trim[:, a:b]
        ry, _ = np.where(sub_ink)
        if len(ry) == 0:
            continue
        ch_crop = inv_trim[ry.min() : ry.max() + 1, a:b]
        ch_h, ch_w = ch_crop.shape
        if ch_h <= max(3, int(line_h * 0.35)) and ch_w >= 3:
            chars.append("-")
            prev_end = b
            continue
        pil = Image.fromarray(np.clip(ch_crop, 0, 255).astype(np.uint8)).resize(
            (14, 18), Image.Resampling.BICUBIC
        )
        vec = np.asarray(pil, dtype=np.float32)
        vec = vec - float(np.mean(vec))
        nrm = float(np.linalg.norm(vec))
        if nrm <= 1e-6:
            continue
        vec = vec / nrm
        best_ch, best_sim = "?", -1.0
        for t_ch in cand_chars:
            t_list = templates.get(t_ch)
            if not t_list:
                continue
            if t_ch == "-" and ch_h > ch_w * 0.85:
                continue
            if t_ch != "-" and ch_h < 5 and ch_w >= 4:
                continue
            sim = max(float(np.sum(vec * t_arr)) for t_arr in t_list)
            if sim > best_sim:
                best_sim, best_ch = sim, t_ch
        chars.append(best_ch)
        prev_end = b
    return "".join(chars).strip()


def _normalize_canvas(img_rgb: np.ndarray) -> np.ndarray:
    """Handle outer padding and whole-sheet 90/180/270 rotations back to canonical 1600x1200."""
    h, w, _ = img_rgb.shape
    if h > w:
        # Sheet was rotated 90 or 270; check whether header/legend bands end up aligned after +90 CCW
        pil = Image.fromarray(img_rgb).rotate(90, expand=True)
        arr = np.asarray(pil)
        gray_a = 0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]
        # In canonical orientation, header bottom edge sits near y=108 (<15% of height), legend top at y=1062
        top_band = float(np.mean(gray_a[95:125, 100:1500] < 120))
        bot_band = float(np.mean(gray_a[-125:-95, 100:1500] < 120))
        # Also header top bar has dense text near y=50..90 while legend sits at y=1100..1140
        top_text = float(np.mean(gray_a[40:95, 45:600] < 140))
        bot_text = float(np.mean(gray_a[-95:-40, 45:600] < 140))
        if bot_text > top_text * 1.4 and top_band < bot_band:
            arr = np.asarray(Image.fromarray(arr).rotate(180))
        img_rgb = arr
        h, w, _ = img_rgb.shape

    if h == CANONICAL_H and w == CANONICAL_W:
        return img_rgb

    gray = 0.299 * img_rgb[..., 0] + 0.587 * img_rgb[..., 1] + 0.114 * img_rgb[..., 2]
    dark = gray < 120
    cand_rows = np.where(np.mean(dark, axis=1) > 0.65)[0]
    cand_cols = np.where(np.mean(dark, axis=0) > 0.65)[0]
    if len(cand_rows) >= 2 and len(cand_cols) >= 2:
        fy0, fy1 = int(cand_rows[0]), int(cand_rows[-1])
        fx0, fx1 = int(cand_cols[0]), int(cand_cols[-1])
        if abs((fx1 - fx0) - (CANONICAL_W - 48)) <= 24 and abs((fy1 - fy0) - (CANONICAL_H - 48)) <= 24:
            cx0 = max(0, fx0 - 24)
            cy0 = max(0, fy0 - 24)
            crop = img_rgb[cy0 : cy0 + CANONICAL_H, cx0 : cx0 + CANONICAL_W]
            if crop.shape[0] == CANONICAL_H and crop.shape[1] == CANONICAL_W:
                return crop

    return np.asarray(Image.fromarray(img_rgb).resize((CANONICAL_W, CANONICAL_H), Image.Resampling.BILINEAR))


def _cluster_centers(vals: np.ndarray) -> list[int]:
    if len(vals) == 0:
        return []
    groups: list[list[int]] = [[int(vals[0])]]
    for v in vals[1:]:
        vi = int(v)
        if vi - groups[-1][-1] <= 4:
            groups[-1].append(vi)
        else:
            groups.append([vi])
    return [int(round(sum(g) / len(g))) for g in groups]


def _detect_grid_geometry(gray: np.ndarray) -> tuple[int, int, int, int]:
    """Detect (grid_size, grid_x0, grid_y0, cell_px) purely from CAD floor-plan grid pixels."""
    sub = gray[120:1050, 40:1200]
    dark = sub < 110
    h_lines = _cluster_centers(np.where(np.sum(dark, axis=1) >= 750)[0] + 120)
    v_lines = _cluster_centers(np.where(np.sum(dark, axis=0) >= 750)[0] + 40)
    if len(h_lines) < 2 or len(v_lines) < 2:
        raise ValueError("Could not detect CAD grid perimeter")

    gy0, gy1 = h_lines[0], h_lines[-1]
    gx0, gx1 = v_lines[0], v_lines[-1]
    span = int(round(0.5 * ((gx1 - gx0) + (gy1 - gy0))))

    # Interior CAD gridlines fall strictly in mid-gray range (135..235), distinct from white aisles (>=240) and dark racks (<110)
    is_grid = (gray > 135) & (gray < 235)
    best_n = 8
    best_score = -1.0
    for cand_n in (8, 10, 12):
        cpx = span / cand_n
        if abs(cpx - round(cpx)) > 2.5:
            continue
        line_hits = 0
        total_checks = 0
        for k in range(1, cand_n):
            xk = int(round(gx0 + k * cpx))
            yk = int(round(gy0 + k * cpx))
            v_col = np.any(is_grid[gy0 + 8 : gy1 - 8, max(0, xk - 1) : xk + 2], axis=1)
            h_row = np.any(is_grid[max(0, yk - 1) : yk + 2, gx0 + 8 : gx1 - 8], axis=0)
            if float(np.mean(v_col)) > 0.35:
                line_hits += 1
            if float(np.mean(h_row)) > 0.35:
                line_hits += 1
            total_checks += 2
        score = line_hits / max(1, total_checks)
        if score > best_score:
            best_score = score
            best_n = cand_n

    cell_px = int(round(span / best_n))
    return best_n, gx0, gy0, cell_px


def _detect_north_deg(gray: np.ndarray) -> int:
    """Detect rotated North compass arrow direction (0, 90, 180, 270) purely from pixels."""
    cx, cy = 1397, 298
    ink = gray < 110
    scores = {
        0: int(np.sum(ink[cy - 66 : cy - 16, cx - 22 : cx + 23])),
        90: int(np.sum(ink[cy - 22 : cy + 23, cx + 16 : cx + 66])),
        180: int(np.sum(ink[cy + 16 : cy + 66, cx - 22 : cx + 23])),
        270: int(np.sum(ink[cy - 22 : cy + 23, cx - 66 : cx - 16])),
    }
    ordered = sorted(scores.items(), key=lambda kv: -kv[1])
    if ordered[0][1] < ordered[1][1] * 1.4:
        raise ValueError(f"Ambiguous compass arrowhead pixels: {scores}")
    return ordered[0][0]


def _detect_meters_per_cell(gray: np.ndarray, cell_px: int) -> int:
    """Calibrate meters_per_cell visually from graphic scale bar width & printed labels."""
    bar_band = np.mean(gray[539:551, 1255:1540] < 100, axis=0) > 0.75
    dark_xs = np.where(bar_band)[0] + 1255
    if len(dark_xs) < 10:
        raise ValueError("Could not detect graphic scale bar left segment")
    # Pick longest contiguous dark run (black left segment, ignoring thin right border of white half)
    runs: list[tuple[int, int]] = []
    r0 = int(dark_xs[0])
    prev = int(dark_xs[0])
    for x in dark_xs[1:]:
        xi = int(x)
        if xi - prev > 2:
            runs.append((r0, prev + 1))
            r0 = xi
        prev = xi
    runs.append((r0, prev + 1))
    bx0, bx_mid = max(runs, key=lambda ab: ab[1] - ab[0])
    half_w = bx_mid - bx0
    total_w = half_w * 2
    scale_bar_cells = max(1, int(round(total_w / cell_px)))

    # Decode tick labels below scale bar (y=564..602)
    lbl_patch = gray[564:602, 1255:1540]
    ink_cols = np.any(lbl_patch < 150, axis=0)
    spans: list[tuple[int, int]] = []
    in_s, s0 = False, 0
    for idx, f in enumerate(ink_cols):
        if f and not in_s:
            s0, in_s = idx, True
        elif not f and in_s:
            spans.append((s0, idx))
            in_s = False
    if in_s:
        spans.append((s0, len(ink_cols)))

    merged: list[tuple[int, int]] = []
    for a, b in spans:
        if merged and a - merged[-1][1] <= 14:
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))

    parsed_nums: list[tuple[int, int]] = []
    for a, b in merged:
        txt = _decode_line_crop(lbl_patch[:, max(0, a - 2) : min(lbl_patch.shape[1], b + 2)], allowed_chars="0123456789M")
        digits = "".join(ch for ch in txt if ch.isdigit())
        if digits:
            xc = 1255 + (a + b) // 2
            parsed_nums.append((xc, int(digits)))

    if not parsed_nums:
        raise ValueError("Could not decode scale bar meter ticks")

    right_xc, right_val = parsed_nums[-1]
    bx1 = bx0 + total_w
    if abs(right_xc - bx_mid) <= abs(right_xc - bx1):
        total_bar_m = right_val * 2
    else:
        total_bar_m = right_val

    if total_bar_m % scale_bar_cells != 0:
        raise ValueError(f"Non-integer meters_per_cell: {total_bar_m} / {scale_bar_cells}")
    return total_bar_m // scale_bar_cells


def _has_marker_badge(cell_rgb: np.ndarray, cpx: int) -> bool:
    """Detect crisp rectangular marker pill badge centered inside cell."""
    bw = min(54, cpx - 10)
    bh = min(28, cpx - 16)
    cx = cell_rgb.shape[1] // 2
    cy = cell_rgb.shape[0] // 2
    y_top = max(0, cy - bh // 2)
    y_bot = min(cell_rgb.shape[0] - 1, cy + bh // 2)
    x_l = max(0, cx - bw // 2)
    x_r = min(cell_rgb.shape[1] - 1, cx + bw // 2)
    if x_r - x_l < 16 or y_bot - y_top < 10:
        return False

    b_ink = np.min(cell_rgb, axis=-1) < 175
    top_dark = float(np.mean(np.any(b_ink[max(0, y_top - 2) : y_top + 3, x_l + 4 : x_r - 4], axis=0)))
    bot_dark = float(np.mean(np.any(b_ink[max(0, y_bot - 2) : y_bot + 3, x_l + 4 : x_r - 4], axis=0)))
    left_dark = float(np.mean(np.any(b_ink[y_top + 3 : y_bot - 3, max(0, x_l - 2) : x_l + 3], axis=1)))
    right_dark = float(np.mean(np.any(b_ink[y_top + 3 : y_bot - 3, max(0, x_r - 2) : x_r + 3], axis=1)))
    return top_dark > 0.72 and bot_dark > 0.72 and left_dark > 0.72 and right_dark > 0.72


def extract_warehouse_from_pixels(png_path: str | Path) -> PixelWarehouse:
    """Reconstruct complete WarehouseRoute grid graph strictly from PNG pixels."""
    raw = np.asarray(Image.open(png_path).convert("RGB"))
    rgb = _normalize_canvas(raw)
    gray = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]

    n, gx0, gy0, cpx = _detect_grid_geometry(gray)
    north_deg = _detect_north_deg(gray)
    mpc = _detect_meters_per_cell(gray, cpx)

    racks: set[tuple[int, int]] = set()
    hazards: set[tuple[int, int]] = set()
    chevrons: dict[tuple[int, int], str] = {}
    markers: dict[str, tuple[int, int]] = {}

    bw = min(54, cpx - 10)
    bh = min(28, cpx - 16)

    for r in range(n):
        for c in range(n):
            y0 = gy0 + r * cpx
            x0 = gx0 + c * cpx
            cell_rgb = rgb[y0 : y0 + cpx, x0 : x0 + cpx]
            cell_gray = gray[y0 : y0 + cpx, x0 : x0 + cpx]

            # 1. Check 4 inset corners [+8..+13] for solid dark Storage Rack
            corners = [
                cell_gray[8:13, 8:13],
                cell_gray[8:13, -13:-8],
                cell_gray[-13:-8, 8:13],
                cell_gray[-13:-8, -13:-8],
            ]
            if float(np.mean([np.mean(cn) for cn in corners])) < 125.0:
                racks.add((r, c))
                continue

            # 2. Check rectangular Marker Badge (ST, DK, B1..B3, E1..E3, C1)
            if _has_marker_badge(cell_rgb, cpx):
                cx = cpx // 2
                cy = cpx // 2
                ix0, iy0 = max(0, cx - bw // 2 + 4), max(0, cy - bh // 2 + 4)
                ix1, iy1 = min(cpx, cx + bw // 2 - 4), min(cpx, cy + bh // 2 - 4)
                txt = _decode_line_crop(cell_gray[iy0:iy1, ix0:ix1], allowed_chars="STDKBEC123")
                mid = txt.replace(" ", "").upper()
                if mid:
                    markers[mid] = (r, c)
                continue

            # 3. Check central non-rack, non-badge symbol: Hazard vs 1-Way Chevron vs Open Aisle
            pad = max(10, int(round(cpx * 0.16)))
            sym_rgb = cell_rgb[pad : cpx - pad, pad : cpx - pad]
            # Colored orange/red symbols stand out strongly in min-channel!
            ink = np.min(sym_rgb, axis=-1) < 165
            ys, xs = np.where(ink)
            if len(ys) < 25:
                continue  # Clean empty aisle

            sc_y = sym_rgb.shape[0] / 2.0
            sc_x = sym_rgb.shape[1] / 2.0
            dy = float(np.mean(ys)) - sc_y
            dx = float(np.mean(xs)) - sc_x

            # Symmetric circle-X hazard has centroid shift < 1.8 px; chevron triangle shifts >= 3.2 px
            if abs(dx) < 1.8 and abs(dy) < 1.8:
                hazards.add((r, c))
            else:
                if abs(dx) >= abs(dy):
                    cdir = "E" if dx < 0 else "W"
                else:
                    cdir = "S" if dy < 0 else "N"
                chevrons[(r, c)] = cdir

    g = _build_pixel_graph(n, racks, hazards, chevrons)
    return PixelWarehouse(
        grid_size=n,
        grid_x0=gx0,
        grid_y0=gy0,
        cell_px=cpx,
        north_deg=north_deg,
        meters_per_cell=mpc,
        racks=racks,
        hazards=hazards,
        chevrons=chevrons,
        markers=markers,
        graph=g,
    )


def _build_pixel_graph(
    n: int,
    racks: set[tuple[int, int]],
    hazards: set[tuple[int, int]],
    chevrons: dict[tuple[int, int], str],
    extra_block: tuple[int, int] | None = None,
) -> nx.DiGraph:
    blocked = racks | hazards
    if extra_block is not None:
        blocked = blocked | {extra_block}
    g = nx.DiGraph()
    for r in range(n):
        for c in range(n):
            if (r, c) not in blocked:
                g.add_node((r, c))
    for r, c in list(g.nodes):
        uc = chevrons.get((r, c))
        for dn, (dr, dc) in STEP_DIRS.items():
            if uc is not None and dn != uc:
                continue
            nr, nc = r + dr, c + dc
            if not (0 <= nr < n and 0 <= nc < n):
                continue
            if (nr, nc) in blocked:
                continue
            vc = chevrons.get((nr, nc))
            if vc is not None and dn != vc:
                continue
            g.add_edge((r, c), (nr, nc))
    return g


def _bfs(g: nx.DiGraph, start: tuple[int, int]) -> dict[tuple[int, int], int]:
    if start not in g:
        return {}
    dists = {start: 0}
    q = deque([start])
    while q:
        cur = q.popleft()
        for nxt in g.successors(cur):
            if nxt not in dists:
                dists[nxt] = dists[cur] + 1
                q.append(nxt)
    return dists


def solve_from_pixels(
    png_path: str | Path,
    skill: str,
    params: dict[str, Any],
) -> tuple[str, PixelWarehouse]:
    """Solve any WarehouseRoute task strictly from PNG pixels and public question params."""
    pw = extract_warehouse_from_pixels(png_path)
    g = pw.graph

    if skill == "shortest_legal_steps":
        src = pw.markers[params["start_id"]]
        tgt = pw.markers[params["target_id"]]
        d = _bfs(g, src)
        if tgt not in d:
            raise ValueError("Pixel witness found no path")
        return str(d[tgt]), pw

    if skill == "rotated_compass_exit":
        src = pw.markers[params["from_id"]]
        d = _bfs(g, src)
        exits = sorted((mid, rc) for mid, rc in pw.markers.items() if mid.startswith("E"))
        reach = [(d[rc], mid, rc) for mid, rc in exits if rc in d]
        reach.sort(key=lambda it: (it[0], it[1]))
        if not reach or (len(reach) >= 2 and reach[1][0] - reach[0][0] < 2):
            raise ValueError("Pixel witness exit ambiguity")
        _, _, ex_rc = reach[0]
        dr = ex_rc[0] - src[0]
        dc = ex_rc[1] - src[1]
        page_deg = (math.degrees(math.atan2(dc, -dr)) + 360.0) % 360.0
        true_deg = (page_deg - pw.north_deg + 360.0) % 360.0
        sector = COMPASS_8[int(((true_deg + 22.5) % 360.0) // 45.0)]
        return sector, pw

    if skill == "scale_distance_m":
        src = pw.markers[params["start_id"]]
        tgt = pw.markers[params["target_id"]]
        d = _bfs(g, src)
        if tgt not in d:
            raise ValueError("Pixel witness found no scale path")
        return str(d[tgt] * pw.meters_per_cell), pw

    if skill == "multi_stop_feasibility":
        wps = params["waypoints"]
        tot = 0
        for a_id, b_id in zip(wps[:-1], wps[1:]):
            a = pw.markers[a_id]
            b = pw.markers[b_id]
            d = _bfs(g, a)
            if b not in d:
                return "NO", pw
            tot += d[b]
        return ("YES" if tot * pw.meters_per_cell <= int(params["budget_m"]) else "NO"), pw

    if skill == "barrier_impact":
        src = pw.markers["ST"]
        chk_rc = pw.markers[params["checkpoint_id"]]
        g_cut = _build_pixel_graph(pw.grid_size, pw.racks, pw.hazards, pw.chevrons, extra_block=chk_rc)
        d_cut = _bfs(g_cut, src)
        blocked = sorted(bid for bid in params["candidate_bins"] if pw.markers[bid] not in d_cut)
        if len(blocked) > 1:
            raise ValueError("Pixel witness found multiple blocked bins")
        return (blocked[0] if len(blocked) == 1 else "NONE"), pw

    raise ValueError(f"Unknown skill: {skill}")


def format_c3_oracle_state(pw: PixelWarehouse) -> str:
    """Format pixel-extracted warehouse floor plan as clean structured text for C3 evaluation."""
    n = pw.grid_size
    lines = [
        f"STRUCTURED WAREHOUSE FLOOR PLAN ({n}x{n}, EXTRACTED FROM IMAGE):",
        f"North Orientation: {pw.north_deg} deg clockwise from Page-Up (0=Up, 90=Right, 180=Down, 270=Left)",
        f"Scale Calibration: 1 grid cell = {pw.meters_per_cell} meters",
        "Markers (row, col; 0-indexed from top-left): "
        + ", ".join(f"{mid}=({rc[0]},{rc[1]})" for mid, rc in sorted(pw.markers.items())),
        f"Blocked Storage Racks (row, col): {sorted(pw.racks)}",
        f"Blocked Hazard Barriers (row, col): {sorted(pw.hazards)}",
        "One-Way Chevron Cells (enter/exit strictly along arrow): "
        + ", ".join(f"({r},{c})->{d}" for (r, c), d in sorted(pw.chevrons.items())),
    ]
    return "\n".join(lines)
