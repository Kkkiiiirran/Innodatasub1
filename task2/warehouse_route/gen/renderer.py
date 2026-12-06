"""Deterministic CAD engineering floor-plan renderer for WarehouseRoute."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.patches as patches
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

from gen.schema import CANVAS_H, CANVAS_W, WarehouseSceneSpec

THEMES: dict[str, dict[str, str]] = {
    "warehouse_light": {
        "bg": "#F8FAFC",
        "panel_bg": "#FFFFFF",
        "ink": "#0F172A",
        "muted": "#475569",
        "gridline": "#CBD5E1",
        "rack_fill": "#334155",
        "rack_hatch": "#475569",
        "hazard_fill": "#DC2626",
        "chevron_fill": "#D97706",
        "start_fill": "#DBEAFE",
        "start_edge": "#1D4ED8",
        "dock_fill": "#E0F2FE",
        "dock_edge": "#0369A1",
        "bin_fill": "#FEF3C7",
        "bin_edge": "#B45309",
        "exit_fill": "#DCFCE7",
        "exit_edge": "#15803D",
        "chk_fill": "#F1F5F9",
        "chk_edge": "#475569",
    },
    "blueprint_amber": {
        "bg": "#EFF6FF",
        "panel_bg": "#FFFFFF",
        "ink": "#0F172A",
        "muted": "#334155",
        "gridline": "#94A3B8",
        "rack_fill": "#1E3A5F",
        "rack_hatch": "#3B5978",
        "hazard_fill": "#B91C1C",
        "chevron_fill": "#B45309",
        "start_fill": "#E0E7FF",
        "start_edge": "#3730A3",
        "dock_fill": "#DBEAFE",
        "dock_edge": "#1E40AF",
        "bin_fill": "#FFEDD5",
        "bin_edge": "#9A3412",
        "exit_fill": "#D1FAE5",
        "exit_edge": "#065F46",
        "chk_fill": "#E2E8F0",
        "chk_edge": "#334155",
    },
    "monochrome_cad": {
        "bg": "#FFFFFF",
        "panel_bg": "#FFFFFF",
        "ink": "#111827",
        "muted": "#374151",
        "gridline": "#CBD5E1",
        "rack_fill": "#1E293B",
        "rack_hatch": "#475569",
        "hazard_fill": "#111827",
        "chevron_fill": "#111827",
        "start_fill": "#F1F5F9",
        "start_edge": "#111827",
        "dock_fill": "#F1F5F9",
        "dock_edge": "#111827",
        "bin_fill": "#FFFFFF",
        "bin_edge": "#111827",
        "exit_fill": "#F1F5F9",
        "exit_edge": "#111827",
        "chk_fill": "#F8FAFC",
        "chk_edge": "#111827",
    },
}

COMPASS_CX = 1397
COMPASS_CY = 298
SCALE_BAR_CX = 1397
SCALE_BAR_Y = 545


@dataclass
class RenderMetadata:
    width: int
    height: int
    text_bboxes: list[dict[str, Any]] = field(default_factory=list)
    probe_points: list[dict[str, Any]] = field(default_factory=list)


def _record_text_bbox(
    renderer: Any,
    text_obj: Any,
    label_id: str,
    region: str,
    out_list: list[dict[str, Any]],
) -> None:
    bb = text_obj.get_window_extent(renderer=renderer)
    x0 = float(bb.x0)
    x1 = float(bb.x1)
    y0_bot = float(bb.y0)
    y1_top = float(bb.y1)
    y0 = CANVAS_H - y1_top
    y1 = CANVAS_H - y0_bot
    out_list.append(
        {
            "id": label_id,
            "region": region,
            "x0": round(x0, 2),
            "y0": round(y0, 2),
            "x1": round(x1, 2),
            "y1": round(y1, 2),
            "width_px": round(x1 - x0, 2),
            "height_px": round(y1 - y0, 2),
        }
    )


def _draw_chevron(
    ax: plt.Axes,
    cx: float,
    cy: float,
    direction: str,
    cell_px: int,
    color: str,
) -> None:
    hl = max(12.0, cell_px * 0.24)
    hb = max(10.0, cell_px * 0.19)
    if direction == "E":
        pts = [(cx - hl, cy - hb), (cx + hl, cy), (cx - hl, cy + hb)]
    elif direction == "W":
        pts = [(cx + hl, cy - hb), (cx - hl, cy), (cx + hl, cy + hb)]
    elif direction == "S":
        pts = [(cx - hb, cy - hl), (cx, cy + hl), (cx + hb, cy - hl)]
    else:  # "N"
        pts = [(cx - hb, cy + hl), (cx, cy - hl), (cx + hb, cy + hl)]
    ax.add_patch(
        patches.Polygon(pts, closed=True, facecolor=color, edgecolor=color, linewidth=1.2, zorder=4)
    )


def _draw_hazard_x(
    ax: plt.Axes,
    cx: float,
    cy: float,
    cell_px: int,
    color: str,
    bg_color: str,
) -> None:
    r_out = max(16.0, cell_px * 0.28)
    r_in = r_out * 0.74
    ax.add_patch(
        patches.Circle((cx, cy), radius=r_out, facecolor=color, edgecolor=color, linewidth=1.5, zorder=4)
    )
    ax.add_patch(
        patches.Circle((cx, cy), radius=r_in, facecolor=bg_color, edgecolor=bg_color, linewidth=0.5, zorder=4.2)
    )
    d = r_in * 0.68
    ax.plot([cx - d, cx + d], [cy - d, cy + d], color=color, linewidth=3.4, solid_capstyle="round", zorder=4.5)
    ax.plot([cx - d, cx + d], [cy + d, cy - d], color=color, linewidth=3.4, solid_capstyle="round", zorder=4.5)


def render_scene(
    scene: WarehouseSceneSpec,
    out_path: str | Path,
    nuisance_kind: str | None = None,
) -> RenderMetadata:
    """Render WarehouseSceneSpec deterministically to 1600x1200 PNG."""
    pal = THEMES.get(scene.theme, THEMES["warehouse_light"])
    fig = plt.figure(figsize=(CANVAS_W / 100.0, CANVAS_H / 100.0), dpi=100, facecolor=pal["bg"])
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0], facecolor=pal["bg"])
    ax.set_xlim(0, CANVAS_W)
    ax.set_ylim(CANVAS_H, 0)
    ax.set_axis_off()

    text_objs: list[tuple[str, str, Any]] = []
    probes: list[dict[str, Any]] = []

    # Outer engineering sheet frame
    ax.add_patch(
        patches.Rectangle(
            (24, 24),
            CANVAS_W - 48,
            CANVAS_H - 48,
            facecolor=pal["bg"],
            edgecolor=pal["ink"],
            linewidth=2.2,
            zorder=1,
        )
    )

    # Header block (y=24..108)
    ax.add_patch(
        patches.Rectangle(
            (24, 24),
            CANVAS_W - 48,
            84,
            facecolor=pal["panel_bg"],
            edgecolor=pal["ink"],
            linewidth=1.8,
            zorder=2,
        )
    )
    t_title = ax.text(
        48,
        54,
        f"WAREHOUSE AMR SAFETY & EGRESS FLOOR PLAN  |  {scene.sheet_code}",
        fontsize=15.5,
        fontweight="bold",
        fontfamily="DejaVu Sans Mono",
        color=pal["ink"],
        va="center",
        ha="left",
        zorder=3,
    )
    text_objs.append(("header_title", "header", t_title))

    t_sub = ax.text(
        48,
        85,
        "STD: ISO 3691-4 / ANSI MH16.1   |   DARK BLOCK = RACK   |   X-CONE = HAZARD   |   ARROW = 1-WAY AISLE",
        fontsize=10.5,
        fontfamily="DejaVu Sans Mono",
        color=pal["muted"],
        va="center",
        ha="left",
        zorder=3,
    )
    text_objs.append(("header_sub", "header", t_sub))

    t_tier = ax.text(
        1552,
        66,
        f"TIER {scene.tier}  |  GRID {scene.grid_size}X{scene.grid_size}",
        fontsize=11.5,
        fontweight="bold",
        fontfamily="DejaVu Sans Mono",
        color=pal["ink"],
        va="center",
        ha="right",
        zorder=3,
    )
    text_objs.append(("header_tier", "header", t_tier))

    # Floor-plan grid frame & cells
    gx0, gy0, cpx, n = scene.grid_x0, scene.grid_y0, scene.cell_px, scene.grid_size
    span = n * cpx
    ax.add_patch(
        patches.Rectangle(
            (gx0, gy0),
            span,
            span,
            facecolor=pal["panel_bg"],
            edgecolor=pal["ink"],
            linewidth=2.4,
            zorder=2,
        )
    )
    for k in range(1, n):
        xk = gx0 + k * cpx
        yk = gy0 + k * cpx
        ax.plot([xk, xk], [gy0, gy0 + span], color=pal["gridline"], linewidth=1.2, zorder=2.2)
        ax.plot([gx0, gx0 + span], [yk, yk], color=pal["gridline"], linewidth=1.2, zorder=2.2)

    # Storage Racks (solid dark blocks filling [x+4..x+cpx-4])
    for r, c in scene.racks:
        rx0 = gx0 + c * cpx + 4
        ry0 = gy0 + r * cpx + 4
        rw = cpx - 8
        ax.add_patch(
            patches.Rectangle(
                (rx0, ry0),
                rw,
                rw,
                facecolor=pal["rack_fill"],
                edgecolor=pal["ink"],
                linewidth=1.1,
                zorder=3,
            )
        )
        # Subtle inner CAD cross-brace
        ax.plot([rx0 + 6, rx0 + rw - 6], [ry0 + 6, ry0 + rw - 6], color=pal["rack_hatch"], linewidth=1.0, zorder=3.2)
        ax.plot([rx0 + 6, rx0 + rw - 6], [ry0 + rw - 6, ry0 + 6], color=pal["rack_hatch"], linewidth=1.0, zorder=3.2)
        # Probe top-center interior of solid rack_fill (completely clear of cross-braces and border)
        probes.append({"kind": "rack", "id": f"R_{r}_{c}", "px": gx0 + c * cpx + cpx // 2, "py": gy0 + r * cpx + 10})

    # One-Way Chevrons
    for ch in scene.chevrons:
        _draw_chevron(ax, ch.px, ch.py, ch.direction, cpx, pal["chevron_fill"])
        probes.append({"kind": "chevron", "id": f"CH_{ch.row}_{ch.col}", "px": ch.px, "py": ch.py, "dir": ch.direction})

    # Hazard Barriers
    for hz in scene.hazards:
        _draw_hazard_x(ax, hz.px, hz.py, cpx, pal["hazard_fill"], pal["panel_bg"])
        probes.append({"kind": "hazard", "id": hz.hazard_id, "px": hz.px, "py": hz.py})

    # Labeled Floor Markers (ST, DK, B1..B3, E1..E3, C1)
    bw = min(54, cpx - 10)
    bh = min(28, cpx - 16)
    m_colors = {
        "start": ("start_fill", "start_edge"),
        "dock": ("dock_fill", "dock_edge"),
        "bin": ("bin_fill", "bin_edge"),
        "exit": ("exit_fill", "exit_edge"),
        "checkpoint": ("chk_fill", "chk_edge"),
    }
    for mk in scene.markers:
        f_key, e_key = m_colors[mk.kind]
        ax.add_patch(
            patches.Rectangle(
                (mk.px - bw / 2.0, mk.py - bh / 2.0),
                bw,
                bh,
                facecolor=pal[f_key],
                edgecolor=pal[e_key],
                linewidth=2.0,
                zorder=5,
            )
        )
        t_mk = ax.text(
            mk.px,
            mk.py,
            mk.marker_id,
            fontsize=11.5,
            fontweight="bold",
            fontfamily="DejaVu Sans Mono",
            color=pal["ink"],
            va="center",
            ha="center",
            zorder=5.5,
        )
        text_objs.append((f"marker_{mk.marker_id}", "viewport", t_mk))
        probes.append({"kind": "marker", "id": mk.marker_id, "px": mk.px, "py": mk.py})

    # Right Sidebar CAD HUD Panel (x=1240..1556, y=132..1038)
    # 1. North Orientation Compass Box
    ax.add_patch(
        patches.Rectangle(
            (1248, 140),
            298,
            290,
            facecolor=pal["panel_bg"],
            edgecolor=pal["ink"],
            linewidth=1.8,
            zorder=2,
        )
    )
    t_ctitle = ax.text(
        COMPASS_CX,
        168,
        "NORTH ORIENTATION",
        fontsize=11.5,
        fontweight="bold",
        fontfamily="DejaVu Sans Mono",
        color=pal["ink"],
        va="center",
        ha="center",
        zorder=3,
    )
    text_objs.append(("compass_title", "hud", t_ctitle))

    ax.add_patch(
        patches.Circle((COMPASS_CX, COMPASS_CY), radius=80, facecolor=pal["panel_bg"], edgecolor=pal["ink"], linewidth=2.0, zorder=3)
    )
    ax.plot([COMPASS_CX - 74, COMPASS_CX + 74], [COMPASS_CY, COMPASS_CY], color=pal["gridline"], linewidth=1.2, zorder=3.1)
    ax.plot([COMPASS_CX, COMPASS_CX], [COMPASS_CY - 74, COMPASS_CY + 74], color=pal["gridline"], linewidth=1.2, zorder=3.1)

    # Unit vector for North arrow on sheet (0=Up, 90=Right, 180=Down, 270=Left)
    ang_vecs = {0: (0.0, -1.0), 90: (1.0, 0.0), 180: (0.0, 1.0), 270: (-1.0, 0.0)}
    ux, uy = ang_vecs[scene.north_deg]
    px_perp, py_perp = -uy, ux
    tip = (COMPASS_CX + ux * 64.0, COMPASS_CY + uy * 64.0)
    base_l = (COMPASS_CX + ux * 8.0 + px_perp * 18.0, COMPASS_CY + uy * 8.0 + py_perp * 18.0)
    base_r = (COMPASS_CX + ux * 8.0 - px_perp * 18.0, COMPASS_CY + uy * 8.0 - py_perp * 18.0)
    ax.add_patch(
        patches.Polygon([tip, base_l, base_r], closed=True, facecolor=pal["ink"], edgecolor=pal["ink"], linewidth=1.2, zorder=4)
    )
    # Tail stem opposite North
    ax.plot(
        [COMPASS_CX - ux * 44.0, COMPASS_CX + ux * 10.0],
        [COMPASS_CY - uy * 44.0, COMPASS_CY + uy * 10.0],
        color=pal["ink"],
        linewidth=3.0,
        zorder=3.8,
    )
    # Bold "N" placed right outside ring tip
    t_n = ax.text(
        COMPASS_CX + ux * 96.0,
        COMPASS_CY + uy * 96.0,
        "N",
        fontsize=15.0,
        fontweight="bold",
        fontfamily="DejaVu Sans Mono",
        color=pal["ink"],
        va="center",
        ha="center",
        zorder=4.5,
    )
    text_objs.append(("compass_N", "hud", t_n))
    probes.append({"kind": "compass_tip", "id": "N_TIP", "px": int(round(COMPASS_CX + ux * 36.0)), "py": int(round(COMPASS_CY + uy * 36.0))})

    # 2. Metric Scale Bar Box
    ax.add_patch(
        patches.Rectangle(
            (1248, 454),
            298,
            188,
            facecolor=pal["panel_bg"],
            edgecolor=pal["ink"],
            linewidth=1.8,
            zorder=2,
        )
    )
    t_stitle = ax.text(
        SCALE_BAR_CX,
        482,
        "SCALE BAR (METERS)",
        fontsize=11.5,
        fontweight="bold",
        fontfamily="DejaVu Sans Mono",
        color=pal["ink"],
        va="center",
        ha="center",
        zorder=3,
    )
    text_objs.append(("scale_title", "hud", t_stitle))

    w_bar = scene.scale_bar_cells * cpx
    bx0 = SCALE_BAR_CX - w_bar / 2.0
    bx_mid = SCALE_BAR_CX
    bx1 = SCALE_BAR_CX + w_bar / 2.0
    bar_h = 18.0
    ax.add_patch(
        patches.Rectangle((bx0, SCALE_BAR_Y - bar_h / 2.0), w_bar / 2.0, bar_h, facecolor=pal["ink"], edgecolor=pal["ink"], linewidth=1.6, zorder=3.5)
    )
    ax.add_patch(
        patches.Rectangle((bx_mid, SCALE_BAR_Y - bar_h / 2.0), w_bar / 2.0, bar_h, facecolor="#FFFFFF", edgecolor=pal["ink"], linewidth=1.6, zorder=3.5)
    )
    for tx in (bx0, bx_mid, bx1):
        ax.plot([tx, tx], [SCALE_BAR_Y + bar_h / 2.0, SCALE_BAR_Y + bar_h / 2.0 + 7.0], color=pal["ink"], linewidth=1.6, zorder=3.6)

    t_s0 = ax.text(bx0, SCALE_BAR_Y + 34, "0", fontsize=11, fontweight="bold", fontfamily="DejaVu Sans Mono", color=pal["ink"], va="center", ha="center", zorder=4)
    text_objs.append(("scale_0", "hud", t_s0))

    total_m = scene.scale_bar_cells * scene.meters_per_cell
    if scene.scale_ticks == "labelled":
        t_sm = ax.text(bx_mid, SCALE_BAR_Y + 34, str(scene.meters_per_cell), fontsize=11, fontweight="bold", fontfamily="DejaVu Sans Mono", color=pal["ink"], va="center", ha="center", zorder=4)
        t_s1 = ax.text(bx1, SCALE_BAR_Y + 34, f"{total_m} M", fontsize=11, fontweight="bold", fontfamily="DejaVu Sans Mono", color=pal["ink"], va="center", ha="center", zorder=4)
        text_objs.extend([("scale_mid", "hud", t_sm), ("scale_end", "hud", t_s1)])
    elif scene.scale_ticks == "end_only":
        t_s1 = ax.text(bx1, SCALE_BAR_Y + 34, f"{total_m} M", fontsize=11, fontweight="bold", fontfamily="DejaVu Sans Mono", color=pal["ink"], va="center", ha="center", zorder=4)
        text_objs.append(("scale_end", "hud", t_s1))
    else:  # half_unlabelled
        t_sm = ax.text(bx_mid, SCALE_BAR_Y + 34, f"{scene.meters_per_cell} M", fontsize=11, fontweight="bold", fontfamily="DejaVu Sans Mono", color=pal["ink"], va="center", ha="center", zorder=4)
        text_objs.append(("scale_mid", "hud", t_sm))

    # 3. Zone & Traffic Rules Reference Box
    ax.add_patch(
        patches.Rectangle(
            (1248, 666),
            298,
            354,
            facecolor=pal["panel_bg"],
            edgecolor=pal["ink"],
            linewidth=1.8,
            zorder=2,
        )
    )
    rules_lines = [
        ("ZONE & TRAFFIC KEY", 11.5, True),
        ("ST : AMR START BAY", 10.0, False),
        ("DK : LOADING DOCK", 10.0, False),
        ("B1-B3 : PICK BINS", 10.0, False),
        ("E1-E3 : FIRE EXITS", 10.0, False),
        ("C1 : CHECKPOINT CELL", 10.0, False),
        ("1-WAY RULE: ENTER OR", 9.5, True),
        ("EXIT CHEVRON CELLS", 9.5, True),
        ("ONLY ALONG ARROW DIR", 9.5, True),
    ]
    for idx_r, (txt_r, fs_r, bold_r) in enumerate(rules_lines):
        t_rl = ax.text(
            1268,
            698 + idx_r * 35,
            txt_r,
            fontsize=fs_r,
            fontweight="bold" if bold_r else "normal",
            fontfamily="DejaVu Sans Mono",
            color=pal["ink"],
            va="center",
            ha="left",
            zorder=3,
        )
        text_objs.append((f"hud_rule_{idx_r}", "hud", t_rl))

    # Footer Legend (y=1062..1176)
    ax.add_patch(
        patches.Rectangle(
            (24, 1062),
            CANVAS_W - 48,
            114,
            facecolor=pal["panel_bg"],
            edgecolor=pal["ink"],
            linewidth=1.8,
            zorder=2,
        )
    )

    # Legend items cleanly spaced
    # 1. Rack
    ax.add_patch(patches.Rectangle((55, 1102), 34, 34, facecolor=pal["rack_fill"], edgecolor=pal["ink"], linewidth=1.2, zorder=3))
    t_l1 = ax.text(102, 1119, "STORAGE RACK", fontsize=10.5, fontweight="bold", fontfamily="DejaVu Sans Mono", color=pal["ink"], va="center", ha="left", zorder=3)
    # 2. Hazard
    _draw_hazard_x(ax, 305, 1119, 64, pal["hazard_fill"], pal["panel_bg"])
    t_l2 = ax.text(335, 1119, "HAZARD BARRIER", fontsize=10.5, fontweight="bold", fontfamily="DejaVu Sans Mono", color=pal["ink"], va="center", ha="left", zorder=3)
    # 3. One-way chevron
    _draw_chevron(ax, 560, 1119, "E", 74, pal["chevron_fill"])
    t_l3 = ax.text(590, 1119, "ONE-WAY AISLE", fontsize=10.5, fontweight="bold", fontfamily="DejaVu Sans Mono", color=pal["ink"], va="center", ha="left", zorder=3)
    # 4. Start/Dock
    ax.add_patch(patches.Rectangle((785, 1106), 44, 26, facecolor=pal["start_fill"], edgecolor=pal["start_edge"], linewidth=1.8, zorder=3))
    t_l4a = ax.text(807, 1119, "ST", fontsize=10.0, fontweight="bold", fontfamily="DejaVu Sans Mono", color=pal["ink"], va="center", ha="center", zorder=4)
    t_l4 = ax.text(840, 1119, "START / DOCK", fontsize=10.5, fontweight="bold", fontfamily="DejaVu Sans Mono", color=pal["ink"], va="center", ha="left", zorder=3)
    # 5. Bin
    ax.add_patch(patches.Rectangle((1045, 1106), 44, 26, facecolor=pal["bin_fill"], edgecolor=pal["bin_edge"], linewidth=1.8, zorder=3))
    t_l5a = ax.text(1067, 1119, "B1", fontsize=10.0, fontweight="bold", fontfamily="DejaVu Sans Mono", color=pal["ink"], va="center", ha="center", zorder=4)
    t_l5 = ax.text(1100, 1119, "PICK BIN", fontsize=10.5, fontweight="bold", fontfamily="DejaVu Sans Mono", color=pal["ink"], va="center", ha="left", zorder=3)
    # 6. Exit
    ax.add_patch(patches.Rectangle((1265, 1106), 44, 26, facecolor=pal["exit_fill"], edgecolor=pal["exit_edge"], linewidth=1.8, zorder=3))
    t_l6a = ax.text(1287, 1119, "E1", fontsize=10.0, fontweight="bold", fontfamily="DejaVu Sans Mono", color=pal["ink"], va="center", ha="center", zorder=4)
    t_l6 = ax.text(1320, 1119, "EMERGENCY EXIT", fontsize=10.5, fontweight="bold", fontfamily="DejaVu Sans Mono", color=pal["ink"], va="center", ha="left", zorder=3)

    text_objs.extend([
        ("leg_1", "legend", t_l1),
        ("leg_2", "legend", t_l2),
        ("leg_3", "legend", t_l3),
        ("leg_4a", "legend", t_l4a),
        ("leg_4", "legend", t_l4),
        ("leg_5a", "legend", t_l5a),
        ("leg_5", "legend", t_l5),
        ("leg_6a", "legend", t_l6a),
        ("leg_6", "legend", t_l6),
    ])

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    bboxes: list[dict[str, Any]] = []
    for tid, region, tobj in text_objs:
        _record_text_bbox(renderer, tobj, tid, region, bboxes)

    buf = np.asarray(fig.canvas.buffer_rgba())[..., :3].copy()
    plt.close(fig)

    img = Image.fromarray(buf, mode="RGB")
    if nuisance_kind == "nuisance_border":
        pad = 36
        padded = Image.new("RGB", (CANVAS_W + 2 * pad, CANVAS_H + 2 * pad), (240, 244, 248))
        padded.paste(img, (pad, pad))
        img = padded
    elif nuisance_kind == "nuisance_rot90":
        img = img.rotate(-90, expand=True)
    elif nuisance_kind == "nuisance_jpeg":
        jbuf = io.BytesIO()
        img.save(jbuf, format="JPEG", quality=75)
        jbuf.seek(0)
        img = Image.open(jbuf).convert("RGB")

    out_p = Path(out_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    if nuisance_kind == "nuisance_jpeg":
        # Keep container extension PNG if path ends in .png, after JPEG 75 artifact compression pass
        img.save(out_p, format="PNG")
    else:
        img.save(out_p, format="PNG")

    return RenderMetadata(
        width=img.width,
        height=img.height,
        text_bboxes=bboxes,
        probe_points=probes,
    )
