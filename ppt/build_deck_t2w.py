"""Build the Track 2 deck for the WarehouseRoute family (dark theme).

Follows the Track 2 build plan (Candidate A: warehouse_route). Facts about the design come from the plan and
from the code in task2/warehouse_route/ (read only). Every RESULT number comes from ppt/task2w_numbers.json,
which holds MOCKUP values until the final run is finished, except Appendix B, which reads the real
task2/warehouse_route/evidence/selftest.json.

    python ppt/build_deck_t2w.py [--team "..."] [--leader "..."] [--video path.mp4] [--final]

Output: ppt/Track2_WarehouseRoute_Deck.pptx
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ["DECK_THEME"] = "t2dark"          # must be set before build_deck is imported
import build_deck as B  # noqa: E402
import build_deck_t2 as T  # noqa: E402
from build_deck import (AMBER, ASSETS, BLACK, BLUE, BODY, GREEN, HEAD, MONO, NUM, ORANGE, RED, SEC, SYM,  # noqa: E402
                        Inches, MSO_ANCHOR, MSO_CONNECTOR, MSO_LINE, MSO_SHAPE, PP_ALIGN, Pt, rgb, stat)
from build_deck_t2 import GREY, LBLUE, T2Deck, hbar, pic, pill, ring, vbars  # noqa: E402

ROOT = B.ROOT
WR = ROOT / "task2" / "warehouse_route"
SAMPLES = WR / "tasks" / "sample_output"
NUMS = ROOT / "ppt" / "task2w_numbers.json"
TERM = "050B14"        # terminal / code panels
CELL = "122240"        # open aisle cell
RACK = "3A4F76"        # rack block
LANE_PERSON = "4B5B78"
LBLUE_DK = "2F6DC4"


class WDeck(T2Deck):
    _MAP = {"0B1220": B.LIGHT["ink"], "5B6675": B.LIGHT["mut"], "F2F5F9": B.LIGHT["card"], "ECEFF3": CELL,
            "0B1A2B": TERM}

    def __init__(self, data, args):
        super().__init__(data, args)
        self.footer = "Track 2 \u00B7 Visual Task Factory \u00B7 WarehouseRoute (AMR floor plans)"


# ------------------------------------------------------------------ tiny worked grid (illustrative)
def solve_grid(grid, start="S", goal="B"):
    """Shortest legal path on a tiny grid. Racks '#', one-way arrows '>' '<' '^' 'v'."""
    arrow = {">": "E", "<": "W", "^": "N", "v": "S"}
    dirs = {"N": (-1, 0), "S": (1, 0), "E": (0, 1), "W": (0, -1)}
    cells = {ch: (r, c) for r, row in enumerate(grid) for c, ch in enumerate(row)}
    s0, g0 = cells[start], cells[goal]
    prev = {s0: None}
    q = deque([s0])
    while q:
        cur = q.popleft()
        if cur == g0:
            break
        for d, (dr, dc) in dirs.items():
            nxt = (cur[0] + dr, cur[1] + dc)
            if not (0 <= nxt[0] < len(grid) and 0 <= nxt[1] < len(grid[0])) or nxt in prev:
                continue
            a, b = grid[cur[0]][cur[1]], grid[nxt[0]][nxt[1]]
            if b == "#" or (a in arrow and arrow[a] != d) or (b in arrow and arrow[b] != d):
                continue
            prev[nxt] = cur
            q.append(nxt)
    path, cur = [], g0
    while cur is not None:
        path.append(cur)
        cur = prev[cur]
    return path[::-1]


def draw_grid(dk, s, th, x0, y0, c, grid, path):
    sym = {">": "\u25B6", "<": "\u25C0", "^": "\u25B2", "v": "\u25BC"}
    for r, row in enumerate(grid):
        for k, ch in enumerate(row):
            x, y = x0 + k * c, y0 + r * c
            dk.box(s, x, y, c, c, fill=RACK if ch == "#" else CELL, line=th["line"], lw=0.75)
            if ch in sym:
                dk.text(s, x, y, c, c, sym[ch], size=20, color=ORANGE, font=SYM, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
            elif ch in "SB":
                lab, col = ("ST", BLUE) if ch == "S" else ("B1", ORANGE)
                dk.box(s, x + 0.12, y + c / 2 - 0.15, c - 0.24, 0.3, fill=th["bg"], line=col, lw=1.5, radius=0.05)
                dk.text(s, x + 0.12, y + c / 2 - 0.15, c - 0.24, 0.3, lab, size=10, color=col, font=HEAD, align=PP_ALIGN.CENTER,
                        anchor=MSO_ANCHOR.MIDDLE)
    pts = [(x0 + (cc + 0.5) * c, y0 + (rr + 0.5) * c) for rr, cc in path]
    def _toward(p, q, d):
        dx, dy = q[0] - p[0], q[1] - p[1]
        n = (dx * dx + dy * dy) ** 0.5
        return (p[0] + dx / n * d, p[1] + dy / n * d)
    pts[0], pts[-1] = _toward(pts[0], pts[1], 0.36 * c), _toward(pts[-1], pts[-2], 0.36 * c)
    dk.arrow(s, pts, color=GREEN, w=3)


# ------------------------------------------------------------------ build
def build(args):
    N = json.loads(NUMS.read_text(encoding="utf-8"))
    ds, fu, va = N["dataset"], N["funnel"], N["validity"]
    total = ds["base"] + ds["twin"] + ds["nuisance"]
    kept = fu["sampled"] - fu["legibility"] - fu["witness_disagree"] - fu["answer_leak"] - fu["duplicate"]
    assert kept == total, f"funnel ({kept}) must equal dataset size ({total})"
    M = {m["short"]: m for m in N["models"]}
    cl, ge = M["Claude"], M["Gemini"]
    prior = round(sum(v["prior"] for v in N["skills"].values()) / len(N["skills"]))
    ab = N["ablation"]
    dk = WDeck({}, args)

    # ================================================================ 1 COVER
    s = dk.prs.slides.add_slide(dk.blank)
    s.background.fill.solid(); s.background.fill.fore_color.rgb = rgb(B.LIGHT["bg"])
    dk.num["cover"] = 1
    s.shapes.add_picture(str(ASSETS / "banner.png"), 0, 0, width=Inches(13.333))
    dk.gradient_stripe(s, 7.42, 0.08)
    th = B.LIGHT
    dk.text(s, 0.6, 4.55, 6.8, 0.3, "Track 2 \u00B7 Visual Task Factory \u00B7 WarehouseRoute", size=14, color=ORANGE, font=HEAD)
    dk.text(s, 0.6, 4.88, 6.8, 1.0, "A visual task factory whose every answer is proven from the pixels.",
            size=27, color=th["ink"], font=HEAD, spacing=0.95)
    dk.text(s, 0.6, 5.95, 6.8, 0.3, [[("Team  ", {"bold": True, "color": ORANGE}), (args.team, {}),
                                      ("     Team leader  ", {"bold": True, "color": ORANGE}), (args.leader, {})]],
            size=11.5, color=th["ink"])
    dk.text(s, 0.6, 6.3, 6.8, 0.8,
            [[("Problem statement  ", {"bold": True, "color": ORANGE}),
              ("Warehouse robots and safety teams route traffic from floor plans. We test whether frontier AI can read those "
               "plans reliably, with questions whose answers are proven, not assumed.", {})]],
            size=11.5, color=th["mut"], spacing=1.05)
    for x, (big, lab) in zip([7.75, 9.55, 11.35],
                             [(f"{total}", ["questions, each", "proven three ways"]),
                              (f"{cl['c1']}%", ["best frontier score", "with the picture"]),
                              (f"{va['witness_agree'] * 100 // total}%", ["of answers rebuilt", "from pixels alone"])]):
        dk.text(s, x, 4.55, 1.9, 0.9, big, size=40, color=th["accent"], font=NUM, bold=True)
        dk.text(s, x, 5.4, 1.75, 0.6, lab, size=11, color=th["mut"])
    cx = 7.75
    for chip, wd in [("Python 3.12", 1.35), ("matplotlib", 1.2), ("NetworkX", 1.1), ("Kaggle", 0.95)]:
        dk.box(s, cx, 6.4, wd, 0.4, fill=th["card"], radius=0.2)
        dk.text(s, cx, 6.4, wd, 0.4, chip, size=10.5, color=th["ink"], font=HEAD, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        cx += wd + 0.12
    dk.trackers.append((s, SEC["Intro"], B.LIGHT, 4.18))
    if dk.show_badge:
        pill(dk, s, 7.75, 6.9, 1.55, "MOCKUP NUMBERS", "FBEBC8", "8A5A00", h=0.22, size=8)
    s.notes_slide.notes_text_frame.text = (
        "We built a factory that draws realistic warehouse floor plans, asks routing questions about them, and proves every answer without "
        "trusting the generator. The numbers on this slide are placeholders until the final run: the size of the question set, the best "
        "frontier model score when it sees the picture, and the share of answers we rebuilt from pixels alone.")

    # ================================================================ 2 PROBLEM
    s, th = dk.new("Problem", key="problem", tmpl="Problem statement",
                   title="A misread hazard or arrow can send a warehouse robot astray.",
                   sub="Robots and safety staff route traffic and plan emergency exits from floor plans. Three symbols carry most of the risk.",
                   notes="This is the kind of sheet we generate: a CAD-style warehouse floor plan. Three things are easy to misread and costly "
                         "when misread: which way north points, whether a cell is blocked by a rack or a red X barrier, and which way a one-way "
                         "aisle arrow lets traffic move. The orange rings show one of each.")
    iw = 6.1
    sc = iw / 1600
    dk.box(s, 0.56, 2.36, iw + 0.08, iw * 0.75 + 0.08, fill=None, line=th["line"], lw=1)
    pic(s, SAMPLES / "wr_demo_t3.png", 0.6, 2.4, w=iw)
    ring(dk, s, 1397, 297, 0.6, 2.4, sc, 1)
    ring(dk, s, 511, 400, 0.6, 2.4, sc, 2)
    ring(dk, s, 947, 402, 0.6, 2.4, sc, 3)
    cards = [("1", "Which way is north?", "The compass rose is rarely pointing up. Read an exit direction against the page and you send people the wrong way."),
             ("2", "Is this aisle blocked?", "Dark blocks are racks and a red X is a hazard barrier. Miss one and the planned route is illegal."),
             ("3", "Which way does traffic flow?", "A one-way arrow may only be entered along its direction. Ignore it and the route meets oncoming traffic.")]
    y = 2.4
    for num, head, body in cards:
        dk.box(s, 7.0, y, 5.73, 1.28, fill=th["card"], radius=0.1)
        dk.box(s, 7.0, y, 0.07, 1.28, fill=RED)
        pill(dk, s, 7.25, y + 0.14, 0.3, num, ORANGE, "FFFFFF", h=0.3, size=10)
        dk.text(s, 7.7, y + 0.13, 4.9, 0.3, head, size=13.5, color=th["ink"], font=HEAD)
        dk.text(s, 7.25, y + 0.5, 5.3, 0.75, body, size=11, color=th["mut"], spacing=1.0)
        y += 1.4
    dk.chip(s, 7.0, 6.62, "AMR", "autonomous mobile robot: a driverless vehicle that carries goods.", 5.73, th, h=0.4)

    # ================================================================ 3 GAP
    s, th = dk.new("Problem", key="gap", tmpl="Problem statement",
                   title="Visual benchmarks are saturated; floor-plan routing is not.",
                   sub="A useful benchmark must sit where frontier models genuinely fail, and it must be fair.",
                   notes="The left side lists families that earlier hackathon pilots found frontier models already solve, so they cannot tell "
                         "models apart. The right side lists the weaknesses reported for exactly the skills our sheets need: maze routing, "
                         "reading a turned compass, and reading an unlabelled scale. These figures come from our research notes, not from our "
                         "own run. Below are the four properties a good visual test needs.")
    dk.text(s, 0.6, 2.35, 5.8, 0.3, "ALREADY SOLVED BY FRONTIER MODELS (earlier pilots)", size=10, color=ORANGE, font=HEAD)
    solved = [("Business bar and stacked charts", 100), ("Clean electrical diagrams", 100), ("ECG strips", 100),
              ("Simple subway routes", 100), ("Gantt charts and calendars", 94)]
    y = 2.72
    for lab, v in solved:
        dk.text(s, 0.6, y, 2.7, 0.3, lab, size=11, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        hbar(dk, s, th, 3.4, y + 0.02, 2.4, v, GREEN, h=0.26)
        y += 0.4
    dk.text(s, 6.9, 2.35, 5.8, 0.3, "STILL HARD: THE SKILLS A FLOOR PLAN NEEDS", size=10, color=RED, font=HEAD)
    for i, (big, lab) in enumerate([("1/20", "mazes solved"), ("0/42", "right with a turned north arrow"), ("54%", "on an unlabelled scale bar")]):
        x = 6.9 + i * 1.98
        dk.box(s, x, 2.72, 1.86, 1.6, fill=th["card"], radius=0.12)
        dk.box(s, x, 2.72, 0.07, 1.6, fill=RED)
        dk.text(s, x + 0.2, 2.8, 1.6, 0.8, big, size=32, color=RED, font=NUM, bold=True)
        dk.text(s, x + 0.2, 3.52, 1.6, 0.75, lab, size=10.5, color=th["mut"], spacing=1.0)
    dk.text(s, 6.9, 4.4, 5.8, 0.3, "Figures as cited in our research notes (earlier hackathon pilots).", size=9.5, color=th["mut"])
    dk.box(s, 0.6, 4.95, 12.1, 0.02, fill=th["line"])
    dk.box(s, 4.3, 4.83, 4.7, 0.28, fill=th["bg"])
    dk.text(s, 4.3, 4.83, 4.7, 0.28, "A GOOD VISUAL TEST NEEDS FOUR THINGS", size=10, color=th["accent"], font=HEAD, align=PP_ALIGN.CENTER,
            anchor=MSO_ANCHOR.MIDDLE)
    need = [("Needs the picture", "A model that never sees the image should do no better than guessing."),
            ("Enough evidence", "Everything required to answer is legible and unambiguous in the image."),
            ("A proven answer", "The reference answer is checked independently of the model under test."),
            ("Real variety", "Several skills and difficulty levels, so the result is more than one number.")]
    for i, (h_, b_) in enumerate(need):
        x = 0.6 + i * 3.08
        dk.box(s, x, 5.3, 2.9, 1.55, fill=th["card"], radius=0.1)
        dk.box(s, x, 5.3, 2.9, 0.07, fill=BLUE)
        dk.text(s, x + 0.2, 5.45, 2.5, 0.3, h_, size=12.5, color=th["ink"], font=HEAD)
        dk.text(s, x + 0.2, 5.82, 2.55, 1.0, b_, size=10.5, color=th["mut"], spacing=1.0)

    # ================================================================ 4 BRIEF
    s, th = dk.new("Idea", key="brief", tmpl="Brief about the idea",
                   title="A seeded factory delivers verified floor-plan questions.",
                   sub="One seed and a few difficulty settings go in. A frozen question set and an evidence report come out.",
                   notes="The idea in one picture. The input is only a random seed and difficulty settings. The factory draws floor plans as "
                         "data, renders them as sheets, proves the answers, then asks the models. Out come the questions with pictures and "
                         "proven answers, a findings report, and a training pack.")
    dk.box(s, 0.6, 2.4, 2.6, 3.7, fill="0E2A52", radius=0.12)
    dk.text(s, 0.85, 2.55, 2.2, 0.3, "INPUT", size=10, color=ORANGE, font=HEAD)
    dk.text(s, 0.85, 2.95, 2.2, 0.5, "A seed", size=20, color="FFFFFF", font=HEAD)
    dk.text(s, 0.85, 3.45, 2.2, 0.3, "seed = 3026", size=10.5, color="9FB0C3", font=MONO)
    dk.text(s, 0.85, 3.95, 2.2, 1.9, ["3 difficulty tiers", "5 skills", "twins and nuisance copies on"], size=11, color="E8EEF5", spacing=1.35)
    dk.box(s, 3.55, 2.4, 5.2, 3.7, fill=th["card"], radius=0.12)
    dk.text(s, 3.8, 2.55, 4.7, 0.3, "THE FACTORY", size=10, color=ORANGE, font=HEAD)
    stepsb = [("1", "Draw a floor plan as data", BLUE), ("2", "Render it as a CAD sheet", BLUE),
              ("3", "Prove each answer three ways", BLUE), ("4", "Ask models, score, explain failures", ORANGE)]
    y = 2.95
    for num, lab, col in stepsb:
        dk.box(s, 3.8, y, 4.7, 0.7, fill=th["bg"], line=th["line"], radius=0.08)
        dk.box(s, 3.8, y, 0.07, 0.7, fill=col)
        dk.text(s, 4.05, y, 0.4, 0.7, num, size=17, color=col, font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 4.5, y, 3.95, 0.7, lab, size=12, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        y += 0.78
    dk.arrow(s, [(3.25, 4.25), (3.5, 4.25)], color=th["mut"], w=2.5)
    dk.arrow(s, [(8.8, 4.25), (9.05, 4.25)], color=th["mut"], w=2.5)
    dk.box(s, 9.1, 2.4, 3.63, 3.7, fill=th["card"], radius=0.12)
    dk.text(s, 9.35, 2.55, 3.2, 0.3, "OUTPUT", size=10, color=ORANGE, font=HEAD)
    dk.text(s, 9.35, 2.95, 3.2, 1.7, ["images/   the sheets", "tasks.jsonl   questions, answers", "manifest.json   hashes, counts"],
            size=10.5, color=th["ink"], font=MONO, spacing=1.35)
    dk.box(s, 9.35, 4.55, 3.15, 0.65, fill=GREEN, radius=0.08)
    dk.text(s, 9.35, 4.55, 3.15, 0.65, ["findings report", "evidence of every check"], size=10.5, color="FFFFFF", font=HEAD,
            align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    dk.box(s, 9.35, 5.3, 3.15, 0.65, fill=ORANGE, radius=0.08)
    dk.text(s, 9.35, 5.3, 3.15, 0.65, ["training pack", "environments + worked solutions"], size=10.5, color="FFFFFF", font=HEAD,
            align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    dk.chip(s, 0.6, 6.3, "Pixel witness", "a checker that reads only the picture, never the data behind it, and rebuilds the answer.", 12.1, th)

    # ================================================================ 5 USP
    s, th = dk.new("Idea", key="usp", tmpl="Opportunity: how it differs, how it solves the problem, USP",
                   title="Every question is delivered with proof of its answer.",
                   sub="The opportunity: a visual benchmark that can be trusted without re-checking each picture by hand.",
                   notes="Three answers the template asks for, on the left. On the right, how we compare with two common ways of making visual "
                         "tests: drawing and labelling by hand, or asking a vision model to produce the images. The ticks are our own assessment.")
    for i, (h_, b_) in enumerate([("How is it different?", "Answers are computed from a drawn floor plan and then re-derived from the picture alone."),
                                  ("How does it solve the problem?", "Questions that fail any check are dropped, so what remains is fair and needs the image."),
                                  ("What is our USP?", "Proof by agreement of three routes, a self-test of the checker, and a split of seeing from reasoning.")]):
        y = 2.4 + i * 1.5
        dk.box(s, 0.6, y, 3.6, 1.36, fill=th["card"], radius=0.1)
        dk.box(s, 0.6, y, 0.07, 1.36, fill=ORANGE)
        dk.text(s, 0.85, y + 0.12, 3.25, 0.3, h_, size=12.5, color=ORANGE, font=HEAD)
        dk.text(s, 0.85, y + 0.5, 3.25, 0.85, b_, size=10.5, color=th["ink"], spacing=1.0)
    gx = 4.5
    dk.box(s, gx, 2.4, 8.23, 0.46, fill=BLACK)
    for j, (c, w_) in enumerate([("Hand-made", 1.4), ("Model-drawn", 1.4), ("Our factory", 1.4)]):
        dk.text(s, gx + 4.03 + j * 1.4, 2.4, w_, 0.46, c, size=11, color="FFB066" if j == 2 else "FFFFFF", font=HEAD,
                align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    rows = [("Repeatable from a seed", "N", "S", "Y"), ("Answer rebuilt from pixels alone", "N", "N", "Y"),
            ("Blind test shows the image is needed", "S", "N", "Y"), ("Twins: one edit flips the answer", "N", "N", "Y"),
            ("Difficulty set by explicit knobs", "S", "S", "Y"), ("Separates seeing from reasoning", "N", "N", "Y")]
    mk = {"Y": ("\u2713", GREEN), "S": ("~", AMBER), "N": ("\u2717", GREY)}
    y = 2.86
    for i, (lab, a, b, c) in enumerate(rows):
        dk.box(s, gx, y, 8.23, 0.6, fill=th["card"] if i % 2 == 0 else th["bg"])
        dk.text(s, gx + 0.2, y, 3.8, 0.6, lab, size=11.5, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        for j, v in enumerate((a, b, c)):
            sym, col = mk[v]
            dk.text(s, gx + 4.03 + j * 1.4, y, 1.4, 0.6, sym, size=15, color=col, font=SYM, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        y += 0.6
    dk.text(s, gx, 6.55, 8.2, 0.3, "\u2713 yes   ~ sometimes   \u2717 rarely.   Our own qualitative assessment, not a measured benchmark.", size=9.5, color=th["mut"])

    # ================================================================ 6 FEATURES
    s, th = dk.new("Idea", key="features", tmpl="List of features offered by the solution",
                   title="Six capabilities convert a seed into verified questions.",
                   sub="Each capability removes one way a visual benchmark can mislead. Blue is plain code; orange involves a model.",
                   notes="Six features, each with the reason it exists. Only the last two involve models, and then only as the thing being "
                         "tested. A twin is a second sheet with one small change that flips the correct answer to the same question. A nuisance "
                         "copy changes only theme, border, JPEG quality or sheet rotation, so the answer must not change.")
    feats = [("1", "Seeded floor-plan generator", "Draws CAD-style sheets: racks, hazard barriers, one-way aisles, a compass and a scale bar.", "The same seed gives the same sheets.", BLUE),
             ("2", "Pixel-only witness", "Rebuilds the aisle graph, north arrow and scale from the PNG alone and re-solves each question.", "The picture really shows the answer.", BLUE),
             ("3", "Self-test of the checker", "Corrupts sheets on purpose, for example erases a hazard barrier, and expects the witness to object.", "The checker itself is tested.", BLUE),
             ("4", "Twins and nuisance copies", "A twin flips one arrow or removes one barrier. A nuisance copy changes only theme, border, JPEG or rotation.", "Guessing and brittleness show up.", BLUE),
             ("5", "Three-way model testing", "Asks each model blind (C0), with the picture (C1), and with the extracted state as text (C3).", "Seeing and reasoning are separated.", ORANGE),
             ("6", "Training pack export", "Turns validated tasks into reward-checked environments and worked solutions.", "The benchmark doubles as data.", ORANGE)]
    for i, (num, head, what, why, col) in enumerate(feats):
        x, y = 0.6 + (i % 3) * 4.1, 2.45 + (i // 3) * 2.3
        dk.box(s, x, y, 3.9, 2.12, fill=th["card"], radius=0.12)
        dk.box(s, x, y, 3.9, 0.08, fill=col)
        dk.text(s, x + 0.22, y + 0.2, 0.5, 0.45, num, size=24, color=col, font=NUM, bold=True)
        dk.text(s, x + 0.7, y + 0.27, 3.1, 0.35, head, size=14, color=th["ink"], font=HEAD)
        dk.text(s, x + 0.22, y + 0.77, 3.5, 0.85, what, size=11, color=th["mut"], spacing=1.0)
        dk.text(s, x + 0.22, y + 1.62, 3.5, 0.4, [[("So  ", {"bold": True, "color": col, "font": HEAD}), (why, {})]], size=11, color=th["ink"])

    # ================================================================ 7 FLOW
    s, th = dk.new("Idea", key="flow", tmpl="Process flow / use-case diagram",
                   title="Workflow: one command in, one findings report out.",
                   sub="Four actors take turns. Only sheets that pass the three-way check reach the models under test.",
                   notes="Read it left to right. The engineer starts a run with a seed. The factory draws the floor plan as data first, then "
                         "renders the sheet. The pixel verifier re-solves from the picture alone. If the three answers do not agree, the task is "
                         "rejected and resampled. Accepted tasks get twins and are frozen. The models answer each task three ways, the factory "
                         "scores them, and the engineer reads the report.")
    lanes = [("Engineer", LANE_PERSON), ("Factory (code)", BLUE), ("Pixel verifier (code)", LBLUE_DK), ("Models under test", ORANGE)]
    ly = [2.4, 3.26, 4.12, 4.98]
    lh = 0.8
    for (name, col), y in zip(lanes, ly):
        dk.box(s, 0.6, y, 12.13, lh, fill=th["card"], radius=0.06)
        dk.box(s, 0.6, y, 1.4, lh, fill=col, radius=0.06)
        dk.text(s, 0.65, y, 1.3, lh, name, size=10.5, color="FFFFFF", font=HEAD, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, spacing=0.95)
    colx = lambda i: 2.15 + i * 1.17
    bw, bh = 1.04, 0.58

    def node(i, lane, label, col):
        x, y = colx(i), ly[lane] + (lh - bh) / 2
        dk.box(s, x, y, bw, bh, fill=col, radius=0.08)
        dk.text(s, x + 0.04, y, bw - 0.08, bh, label, size=9, color="FFFFFF", font=HEAD, align=PP_ALIGN.CENTER,
                anchor=MSO_ANCHOR.MIDDLE, spacing=0.92)

    cy = lambda lane: ly[lane] + lh / 2
    cxm = lambda i: colx(i) + bw / 2
    top = lambda lane: ly[lane] + (lh - bh) / 2
    bot = lambda lane: ly[lane] + (lh + bh) / 2
    node(0, 0, "Run one command (seed)", LANE_PERSON)
    node(1, 1, "Draw floor plan as data (JSON)", BLUE)
    node(2, 1, "Render the sheet (PNG)", BLUE)
    node(3, 2, "Re-solve from pixels only", LBLUE_DK)
    node(5, 1, "Add twins, freeze bundle", BLUE)
    node(6, 3, "Answer each task: C0, C1, C3", ORANGE)
    node(7, 1, "Score and write report", BLUE)
    node(8, 0, "Review findings", LANE_PERSON)
    dxc, dyc = cxm(4), cy(2)
    dk.box(s, dxc - 0.6, dyc - 0.37, 1.2, 0.74, fill=GREEN, shape=MSO_SHAPE.DIAMOND)
    dk.text(s, dxc - 0.42, dyc - 0.3, 0.84, 0.6, "All three answers agree?", size=8, color="FFFFFF", font=HEAD,
            align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, spacing=0.88)
    A = th["mut"]
    dk.arrow(s, [(colx(0) + bw, cy(0)), (cxm(1), cy(0)), (cxm(1), top(1))], color=A)
    dk.arrow(s, [(colx(1) + bw, cy(1)), (colx(2), cy(1))], color=A)
    dk.arrow(s, [(colx(2) + bw, cy(1)), (cxm(3), cy(1)), (cxm(3), top(2))], color=A)
    dk.arrow(s, [(colx(3) + bw, cy(2)), (dxc - 0.6, cy(2))], color=A)
    dk.arrow(s, [(dxc + 0.6, cy(2)), (cxm(5), cy(2)), (cxm(5), bot(1))], color=GREEN)
    dk.text(s, dxc + 0.63, cy(2) - 0.27, 0.4, 0.2, "yes", size=9, color=GREEN, font=HEAD)
    dk.arrow(s, [(colx(5) + bw, cy(1)), (cxm(6), cy(1)), (cxm(6), top(3))], color=A)
    dk.arrow(s, [(colx(6) + bw, cy(3)), (cxm(7), cy(3)), (cxm(7), bot(1))], color=ORANGE)
    dk.arrow(s, [(colx(7) + bw, cy(1)), (cxm(8), cy(1)), (cxm(8), bot(0))], color=GREEN)
    dk.arrow(s, [(dxc, cy(2) + 0.37), (dxc, 5.25)], color=RED, w=1.5)
    dk.text(s, dxc - 1.3, 5.3, 2.6, 0.3, "no: reject the task and resample", size=9, color=RED, font=HEAD, align=PP_ALIGN.CENTER)
    dk.box(s, 0.6, 6.25, 0.22, 0.22, fill=ORANGE, radius=0.04)
    dk.text(s, 0.9, 6.23, 2.2, 0.26, "a model is being tested", size=10, color=th["mut"])
    dk.box(s, 2.9, 6.25, 0.22, 0.22, fill=BLUE, radius=0.04)
    dk.text(s, 3.2, 6.23, 1.8, 0.26, "plain code", size=10, color=th["mut"])
    dk.box(s, 4.5, 6.25, 0.22, 0.22, fill=LANE_PERSON, radius=0.04)
    dk.text(s, 4.8, 6.23, 1.2, 0.26, "a person", size=10, color=th["mut"])
    dk.text(s, 6.2, 6.23, 6.5, 0.5, "The loop runs for every candidate task. Models only ever receive the picture and the question, never the answer key.",
            size=10, color=th["mut"], spacing=1.0)

    # ================================================================ 8 ARCHITECTURE
    s, th = dk.new("Architecture", key="arch", tmpl="Architecture diagram of the proposed solution",
                   title="Code generates and verifies; models only answer.",
                   sub="System view. Models receive only the picture and the question; the answer key and pixel witness stay on the build side.",
                   notes="This is the system. The top band is the build side, and it contains no model: it draws the floor plan as data, solves "
                         "it a second way, renders the sheet, rebuilds the answer from pixels, runs the eight checks and freezes the bundle. Only "
                         "the frozen pictures and questions cross the dashed line. The bottom band asks the models, scores strictly, computes the "
                         "baselines, writes the report and audits every number in it.")
    dk.box(s, 0.6, 2.38, 12.13, 1.95, fill="0F2547", radius=0.08)
    dk.text(s, 0.8, 2.42, 7, 0.24, "BUILD AND PROVE: plain code, no model", size=9, color=th["accent"], font=HEAD)
    dk.box(s, 0.6, 4.78, 12.13, 1.98, fill="2A2018", radius=0.08)
    dk.text(s, 0.8, 4.82, 8, 0.24, "TEST: models answer, code scores", size=9, color=ORANGE, font=HEAD)
    ln = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(0.5), Inches(4.55), Inches(12.85), Inches(4.55))
    ln.line.color.rgb = rgb(ORANGE); ln.line.width = Pt(1.5); ln.line.dash_style = MSO_LINE.DASH
    mw, mg, mx0 = 1.72, 0.3, 0.75
    slot = lambda i: mx0 + i * (mw + mg)

    def mod(i, y, h, n, name, desc, col):
        x = slot(i)
        dk.box(s, x, y, mw, h, fill=th["bg"], line=th["line"], radius=0.08)
        dk.box(s, x, y, 0.07, h, fill=col)
        pill(dk, s, x + mw - 0.34, y + h - 0.34, 0.26, str(n), col, "FFFFFF", h=0.26, size=8.5)
        dk.text(s, x + 0.16, y + 0.1, mw - 0.2, 0.3, name, size=8.5, color=th["ink"], font=MONO, bold=True)
        dk.text(s, x + 0.16, y + 0.4, mw - 0.26, h - 0.7, desc, size=9, color=th["mut"], spacing=0.98)

    y1, y2, mh = 2.72, 5.12, 1.38
    build_ = [("gen/layout.py", "Samples a floor plan: racks, hazards, arrows, markers."),
              ("gen/solver.py", "Solves each question from the data by a second method."),
              ("gen/renderer.py", "Draws the CAD sheet with matplotlib at 1600 \u00D7 1200."),
              ("validate/witness.py", "Reads only the PNG and rebuilds the aisle graph."),
              ("validate/checks.py", "Eight checks, plus a corruption self-test."),
              ("factory/runner.py", "Adds twins and nuisance copies; writes the manifest.")]
    for i, (n_, d_) in enumerate(build_):
        mod(i, y1, mh, i + 1, n_, d_, BLUE)
        if i < 5:
            dk.arrow(s, [(slot(i) + mw, y1 + mh / 2), (slot(i + 1), y1 + mh / 2)], color=th["mut"], w=1.5)
    test = [(5, "eval/api_eval.py", "Asks each model blind, with picture, and with state text.", ORANGE),
            (4, "eval/scoring.py", "Strict FINAL ANSWER parser and error types.", BLUE),
            (3, "eval/baselines.py", "Majority guess, twin and nuisance statistics.", BLUE),
            (2, "eval/report.py", "Findings report: C0, C1, C3, twins, causes.", BLUE),
            (1, "validate/audit.py", "Recomputes every number in the report.", BLUE)]
    for k, (i, n_, d_, col) in enumerate(test):
        mod(i, y2, mh, 7 + k, n_, d_, col)
        dk.arrow(s, [(slot(i), y2 + mh / 2), (slot(i - 1) + mw, y2 + mh / 2)], color=th["mut"], w=1.5)
    dk.box(s, slot(0), y2, mw, mh, fill=GREEN, radius=0.08)
    dk.text(s, slot(0), y2, mw, mh, ["tasks/", "results/", "product/", "evidence/"], size=10.5, color="FFFFFF", font=MONO,
            align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, spacing=1.15)
    dk.arrow(s, [(slot(5) + mw / 2, y1 + mh), (slot(5) + mw / 2, y2)], color=ORANGE, w=2.25)
    pill(dk, s, 7.6, 4.44, 3.55, "frozen bundle: pictures + questions only", th["bg"], ORANGE, h=0.24, size=8.5)
    dk.box(s, 7.6, 4.44, 3.55, 0.24, fill=None, line=ORANGE, lw=1, radius=0.12)

    # ================================================================ 9 THREE ROUTES
    s, th = dk.new("Architecture", key="routes", tmpl="Architecture diagram of the proposed solution", mock=True,
                   title="Triple verification: three independent routes must agree.",
                   sub="A task is retained only when the generator, a second solver and a pixel-only witness all give the same answer.",
                   notes="This is the core of the validity argument. Route one is the generator's own truth from the floor plan it drew. Route "
                         "two solves the same data with a separate shortest-path search. Route three never sees the data: it reads only the PNG, "
                         "finds the grid, racks, barriers, arrows, compass and scale bar, rebuilds the aisle graph and solves again. If any "
                         "route disagrees, the picture is ambiguous or the generator is wrong, and either way the task is dropped.")
    routes = [("1", "Generator truth", "Input: the floor-plan data it drew.",
               "The sampler holds the floor plan as a graph, so it knows the answer by construction.", BLUE),
              ("2", "Independent solver", "Input: the same floor-plan data.",
               "A second shortest-path search over the data, so a bug in the first cannot hide.", BLUE),
              ("3", "Pixel-only witness", "Input: the PNG and nothing else.",
               "Finds the grid, racks, X barriers and arrows; reads the north arrow, scale bar and ST / B / E badges; rebuilds the aisle graph.", LBLUE)]
    for i, (num, head, inp, body, col) in enumerate(routes):
        x = 0.6 + i * 4.1
        dk.box(s, x, 2.4, 3.9, 2.45, fill=th["card"], radius=0.12)
        dk.box(s, x, 2.4, 3.9, 0.08, fill=col)
        dk.text(s, x + 0.22, 2.58, 0.5, 0.45, num, size=24, color=col, font=NUM, bold=True)
        dk.text(s, x + 0.72, 2.65, 3.1, 0.35, head, size=14, color=th["ink"], font=HEAD)
        dk.text(s, x + 0.22, 3.2, 3.5, 0.3, inp, size=10.5, color=ORANGE, font=HEAD)
        dk.text(s, x + 0.22, 3.58, 3.5, 1.2, body, size=11, color=th["mut"], spacing=1.02)
        if i < 2:
            dk.text(s, x + 3.9, 3.35, 0.2, 0.6, "=", size=24, color=th["mut"], font=NUM, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    dk.arrow(s, [(6.15, 4.9), (6.15, 5.25)], color=GREEN, w=2.5)
    dk.box(s, 0.6, 5.25, 12.13, 0.75, fill=GREEN, radius=0.1)
    dk.text(s, 0.6, 5.25, 12.13, 0.75, "Keep the task only if all three answers match", size=16, color="FFFFFF", font=HEAD,
            align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    dk.text(s, 0.6, 6.25, 12.1, 0.6,
            [[("When they disagree  ", {"font": HEAD, "color": AMBER}),
              (f"the picture is ambiguous or the generator is wrong. In the pilot run, {fu['witness_disagree']} of {fu['sampled']} candidates were dropped here.", {})]],
            size=11.5, color=th["ink"], spacing=1.0)

    # ================================================================ 10 ISOLATION
    s, th = dk.new("Architecture", key="isolation", tmpl="Architecture diagram of the proposed solution",
                   title="Strict isolation: no model ever sees the answer key.",
                   sub="Access matrix. Only condition C3 receives text extracted from the picture, and never the key.",
                   notes="This is the access design. The generator writes everything. The independent solver sees the data and the question. "
                         "The witness sees the picture and the question. The models never see the data or the key: C0 gets the question only, "
                         "C1 gets the picture and the question, and C3 gets the question plus the structure the witness extracted.")
    cols = ["Floor-plan data", "Picture", "Question", "Answer key", "Witness text"]
    rowsd = [("Generator", "draws and keys the task", ["W", "W", "W", "W", "N"], None),
             ("Independent solver", "second route to the answer", ["S", "N", "S", "W", "N"], None),
             ("Pixel witness", "third route, picture only", ["N", "S", "S", "N", "W"], None),
             ("Model, blind (C0)", "question only", ["N", "N", "S", "N", "N"], ORANGE),
             ("Model, picture (C1)", "picture and question", ["N", "S", "S", "N", "N"], ORANGE),
             ("Model, state (C3)", "extracted text and question", ["N", "N", "S", "N", "S"], ORANGE)]
    gx, cw_ = 3.9, 1.76
    dk.box(s, 0.6, 2.4, 12.13, 0.46, fill=BLACK)
    dk.text(s, 0.8, 2.4, 3, 0.46, "Who", size=11, color="FFFFFF", font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
    for j, c in enumerate(cols):
        dk.text(s, gx + j * cw_, 2.4, cw_, 0.46, c, size=11, color="FFB066" if c == "Answer key" else "FFFFFF", font=HEAD,
                align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    pl = {"W": ("writes", BLUE, "FFFFFF"), "S": ("sees", "123D33", "5FE0AE"), "N": ("\u2717", CELL, GREY)}
    y = 2.86
    for i, (name, desc, cells, dot) in enumerate(rowsd):
        dk.box(s, 0.6, y, 12.13, 0.62, fill=th["card"] if i % 2 == 0 else th["bg"])
        if dot:
            dk.box(s, 0.78, y + 0.12, 0.1, 0.38, fill=dot)
        dk.text(s, 0.98, y + 0.06, 2.9, 0.28, name, size=11.5, color=th["ink"], font=HEAD)
        dk.text(s, 0.98, y + 0.34, 2.9, 0.22, desc, size=9, color=th["mut"])
        for j, c in enumerate(cells):
            lab, fillc, fg = pl[c]
            px = gx + j * cw_ + (cw_ - 1.15) / 2
            dk.box(s, px, y + 0.15, 1.15, 0.32, fill=fillc, radius=0.16)
            dk.text(s, px, y + 0.15, 1.15, 0.32, lab, size=10 if c != "N" else 12, color=fg, font=HEAD if c != "N" else SYM, bold=True,
                    align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        y += 0.62
    dk.box(s, gx + 3 * cw_, 2.86, cw_, 3.72, fill=None, line=AMBER, lw=1.5, radius=0.04)
    dk.text(s, 0.6, 6.68, 12.1, 0.4,
            [[("Why it matters  ", {"font": HEAD, "color": AMBER}),
              ("C0 proves the picture is needed. C3 shows what a model can do once the picture has been read for it.", {})]],
            size=10.5, color=th["mut"], spacing=1.0)

    # ================================================================ 11 EIGHT CHECKS + FUNNEL
    s, th = dk.new("Architecture", key="gauntlet", tmpl="Architecture diagram of the proposed solution", mock=True,
                   title="Eight validation gates filter every candidate question.",
                   sub=f"Of {fu['sampled']} candidate tasks in the pilot run, {kept} survived. Each check removes a different kind of flaw.",
                   notes="These are the eight gates every candidate must pass, in order. On the right is the rejection funnel from the run: how "
                         "many candidates entered and how many each gate removed. Keeping the count of rejections is itself evidence that the "
                         "gates do real work.")
    checks = [("1", "Schema", "Required fields, valid answer type, tolerance stated."),
              ("2", "Data first", "The data file was written before the picture."),
              ("3", "Three routes agree", "Generator, solver and pixel witness match."),
              ("4", "Picture matches data", "Colour probes confirm racks, arrows and compass are drawn."),
              ("5", "Legible", "Text is at least 8 px tall and does not overlap."),
              ("6", "No leak", "The answer does not appear in the question text."),
              ("7", "Twin and unique", "The twin flips the answer; no near-duplicate pictures."),
              ("8", "Rebuilds exactly", "The same seed reproduces the same bytes.")]
    for i, (num, head, body) in enumerate(checks):
        x, y = 0.6 + (i % 4) * 1.95, 2.4 + (i // 4) * 2.2
        dk.box(s, x, y, 1.8, 2.05, fill=th["card"], radius=0.1)
        dk.box(s, x, y, 1.8, 0.07, fill=BLUE)
        dk.text(s, x + 0.15, y + 0.14, 0.5, 0.4, num, size=20, color=th["accent"], font=NUM, bold=True)
        dk.text(s, x + 0.15, y + 0.58, 1.55, 0.5, head, size=11.5, color=th["ink"], font=HEAD, spacing=0.95)
        dk.text(s, x + 0.15, y + 1.1, 1.55, 0.9, body, size=9.5, color=th["mut"], spacing=1.0)
    dk.text(s, 8.7, 2.4, 4, 0.3, "REJECTION FUNNEL (PILOT RUN)", size=10, color=ORANGE, font=HEAD)
    stages = [("Candidates sampled", fu["sampled"], BLUE),
              ("After legibility", fu["sampled"] - fu["legibility"], BLUE),
              ("After three-way agreement", fu["sampled"] - fu["legibility"] - fu["witness_disagree"], BLUE),
              ("After leak check", fu["sampled"] - fu["legibility"] - fu["witness_disagree"] - fu["answer_leak"], BLUE),
              ("Accepted after de-duplication", kept, GREEN)]
    y = 2.78
    for lab, v, col in stages:
        dk.text(s, 8.7, y, 4.0, 0.25, lab, size=10, color=th["mut"])
        hbar(dk, s, th, 8.7, y + 0.27, 3.2, v, col, vmax=fu["sampled"], h=0.28, fmt="{:,.0f}")
        y += 0.78
    dk.text(s, 0.6, 6.85, 7.7, 0.25, "Then the checker itself is attacked: see the self-test on the validity slide.", size=10, color=th["mut"])

    # ================================================================ 12 C0 / C1 / C3
    s, th = dk.new("Architecture", key="cond", tmpl="Architecture diagram of the proposed solution",
                   title="Three evaluation conditions separate seeing from reasoning.",
                   sub="The question is identical across conditions. Only what the model is allowed to see changes.",
                   notes="Three conditions per model. C0 is blind: only the question. C1 is the real test: picture plus question. C3 is the "
                         "diagnostic: the question plus the structure our witness extracted, with no picture. Subtracting C0 from C1 measures "
                         "how much the picture helps. Subtracting C1 from C3 measures what is lost in reading the picture. Whatever remains "
                         "wrong in C3 is reasoning, not perception. The C3 text shown is abridged and illustrative.")
    conds = [("C0", "Blind", "Question only. No picture.", "Proves the picture is needed.", GREY),
             ("C1", "Picture", "The picture and the question.", "The real test of seeing and reasoning.", BLUE),
             ("C3", "State as text", "The question plus the aisle graph our witness read from the picture. No picture.", "Isolates reasoning from perception.", ORANGE)]
    for i, (code, head, what, why, col) in enumerate(conds):
        x = 0.6 + i * 4.1
        dk.box(s, x, 2.4, 3.9, 3.0, fill=th["card"], radius=0.12)
        dk.box(s, x, 2.4, 3.9, 0.08, fill=col)
        dk.text(s, x + 0.22, 2.58, 1.0, 0.5, code, size=26, color=col, font=NUM, bold=True)
        dk.text(s, x + 1.2, 2.68, 2.6, 0.35, head, size=14, color=th["ink"], font=HEAD)
        dk.text(s, x + 0.22, 3.2, 3.5, 0.65, what, size=11, color=th["mut"], spacing=1.0)
        if code == "C1":
            pic(s, SAMPLES / "wr_demo_t1.png", x + 0.35, 3.92, w=1.4)
            dk.text(s, x + 1.95, 4.05, 1.8, 1.0, "a floor plan like the one on slide " + str(dk.num["problem"]), size=9.5, color=th["mut"], spacing=1.0)
        elif code == "C3":
            dk.box(s, x + 0.22, 3.9, 3.45, 1.1, fill=TERM, radius=0.06)
            dk.text(s, x + 0.32, 3.95, 3.3, 1.05,
                    ["Grid 8x8, 3 m per cell, north = up", "Racks: 14   Hazards: (4,0)",
                     "One-way: (0,1)=W (1,2)=N (3,0)=W (4,3)=N",
                     "Markers: ST(0,0) DK(0,4) B1(4,6) B2(3,1) B3(2,3)", "Exits: E1(0,2) E2(7,3)   Checkpoint: C1(6,1)"],
                    size=7.5, color="E8EEF5", font=MONO, spacing=1.05)
        else:
            dk.box(s, x + 0.22, 3.95, 3.45, 1.0, fill=CELL, line=th["line"], lw=1, radius=0.06)
            dk.text(s, x + 0.22, 3.95, 3.45, 1.0, "(no image)", size=12, color=GREY, font=HEAD, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, x + 0.22, 5.08, 3.5, 0.3, [[("So  ", {"bold": True, "color": col if col != GREY else th["mut"], "font": HEAD}), (why, {})]], size=10.5, color=th["ink"])
    dk.box(s, 0.6, 5.65, 5.95, 1.2, fill=th["card"], radius=0.1)
    dk.box(s, 0.6, 5.65, 0.07, 1.2, fill=BLUE)
    dk.text(s, 0.85, 5.72, 5.6, 0.3, "C1 \u2212 C0  =  how much the picture helps", size=12.5, color=th["ink"], font=HEAD)
    dk.text(s, 0.85, 6.1, 5.6, 0.7, "If it is near zero, the question could be answered without looking, and the task is not a vision test.", size=10.5, color=th["mut"], spacing=1.0)
    dk.box(s, 6.78, 5.65, 5.95, 1.2, fill=th["card"], radius=0.1)
    dk.box(s, 6.78, 5.65, 0.07, 1.2, fill=ORANGE)
    dk.text(s, 7.03, 5.72, 5.6, 0.3, "C3 \u2212 C1  =  what is lost in reading the picture", size=12.5, color=th["ink"], font=HEAD)
    dk.text(s, 7.03, 6.1, 5.6, 0.7, "A large gap means the model reasons well once the structure is given, but fails to see it.", size=10.5, color=th["mut"], spacing=1.0)

    # ================================================================ 13 EXAMPLE: tiers (real sheets)
    s, th = dk.new("Example", key="example", tmpl="Process flow (worked example)",
                   title="Difficulty tiers: the same sheet grows from 8\u00D78 to 12\u00D712.",
                   sub="Two real sheets from the generator. The tier changes the grid, hazards, one-way aisles, compass and scale bar.",
                   notes="Two real sheets from the generator, one at tier 1 and one at tier 3. Tier 1 is an 8 by 8 grid with the compass pointing "
                         "up and a labelled scale bar. Tier 3 is a 12 by 12 grid, monochrome, with a turned compass, up to five hazard barriers, "
                         "more one-way aisles and a scale bar with half its ticks removed. The table lists the knobs from the generator code.")
    iw = 4.0
    for i, (name, lab) in enumerate([("wr_demo_t1.png", "Tier 1 sheet: 8\u00D78, north up"), ("wr_demo_t3.png", "Tier 3 sheet: 12\u00D712, north turned")]):
        x = 0.6 + i * 4.2
        dk.box(s, x - 0.04, 2.36, iw + 0.08, iw * 0.75 + 0.08, fill=None, line=th["line"], lw=1)
        pic(s, SAMPLES / name, x, 2.4, w=iw)
        dk.text(s, x, 2.4 + iw * 0.75 + 0.12, iw, 0.3, lab, size=11.5, color=th["ink"], font=HEAD)
    dk.text(s, 0.6, 5.85, 8.2, 0.9,
            [[("Same question, harder sheet  ", {"font": HEAD, "color": ORANGE}),
              ("A tier 3 question asks for the same kind of route, but the model must follow it through more aisles, around more barriers, "
               "and against a compass that no longer points up.", {})]], size=10.5, color=th["ink"], spacing=1.02)
    dk.box(s, 8.95, 2.4, 3.78, 4.4, fill=th["card"], radius=0.12)
    dk.text(s, 9.15, 2.5, 3.4, 0.3, "WHAT EACH TIER CHANGES", size=10, color=ORANGE, font=HEAD)
    dk.text(s, 11.15, 2.82, 0.7, 0.28, "Tier 1", size=9.5, color=th["accent"], font=HEAD, align=PP_ALIGN.CENTER)
    dk.text(s, 11.9, 2.82, 0.75, 0.28, "Tier 3", size=9.5, color=th["accent"], font=HEAD, align=PP_ALIGN.CENTER)
    knobs = [("Grid size", "8\u00D78", "12\u00D712"), ("Hazard barriers", "1\u20132", "3\u20135"), ("One-way aisles", "4", "10"),
             ("North arrow", "up or right", "turned"), ("Scale ticks", "labelled", "half missing"), ("Look", "light", "monochrome")]
    y = 3.14
    for k, a, b in knobs:
        dk.box(s, 9.1, y + 0.5, 3.48, 0.012, fill=th["line"])
        dk.text(s, 9.15, y, 1.9, 0.5, k, size=10.5, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 11.1, y, 0.8, 0.5, a, size=10, color=th["mut"], font=HEAD, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 11.85, y, 0.85, 0.5, b, size=10, color=th["ink"], font=HEAD, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        y += 0.56

    # ================================================================ 14 EXAMPLE: twin schematic (computed)
    gridA = ["S.>.B", ".###.", "....."]
    gridB = ["S.<.B", ".###.", "....."]
    pa, pb = solve_grid(gridA), solve_grid(gridB)
    na, nb = len(pa) - 1, len(pb) - 1
    manh = abs(pa[0][0] - pa[-1][0]) + abs(pa[0][1] - pa[-1][1])
    s, th = dk.new("Example", key="twin", tmpl="Process flow (worked example)",
                   title="Twin floor plans: one arrow flip changes the correct answer.",
                   sub="Illustrative 5\u00D73 grid; real sheets are 8\u00D78 to 12\u00D712. The path lengths are computed by the same rules as the solver.",
                   notes="A schematic of a twin pair. The grid is tiny so you can check it by eye. In plan A the one-way arrow points east, so the "
                         "robot goes straight along the top aisle: four steps. In plan B the arrow is flipped, so the robot may not enter it "
                         f"heading east and must detour round the rack block: {nb} steps. The question text is identical. The planted decoy is "
                         "the straight-line answer, which is only right for plan A. A model that ignores the picture gives one number twice, "
                         "so it cannot get the pair right.")
    gc = 0.74
    for i, (g, p, n, lab, col) in enumerate([(gridA, pa, na, "Plan A: arrow points east", GREEN), (gridB, pb, nb, "Plan B: arrow flipped west", RED)]):
        x = 0.6 + i * 4.45
        dk.box(s, x, 2.4, 4.3, 4.3, fill=th["card"], radius=0.12)
        dk.text(s, x + 0.25, 2.55, 3.8, 0.3, lab, size=12.5, color=th["ink"], font=HEAD)
        draw_grid(dk, s, th, x + 0.3, 3.15, gc, g, p)
        dk.text(s, x + 0.25, 5.55, 2.4, 0.4, "Shortest legal path", size=11, color=th["mut"])
        pill(dk, s, x + 2.7, 5.55, 1.3, f"answer: {n}", col, "FFFFFF", h=0.34, size=11)
        dk.text(s, x + 0.25, 6.05, 3.8, 0.5, "S to B1, avoiding racks (shaded) and entering arrows only along them.", size=9.5, color=th["mut"], spacing=1.0)
    dk.box(s, 9.55, 2.4, 3.18, 4.3, fill=th["card"], radius=0.12)
    dk.text(s, 9.75, 2.52, 2.8, 0.3, "THE QUESTION (BOTH PLANS)", size=10, color=ORANGE, font=HEAD)
    dk.text(s, 9.75, 2.88, 2.8, 1.2, "How many aisle steps from ST to B1, obeying racks and one-way arrows?", size=11, color=th["ink"], spacing=1.02)
    dk.text(s, 9.75, 4.0, 2.8, 0.3, "PLANTED DECOY", size=10, color=ORANGE, font=HEAD)
    dk.text(s, 9.75, 4.3, 2.8, 0.9, f"{manh}, the straight route that ignores the arrow. Right for plan A, wrong for plan B.", size=10.5, color=th["ink"], spacing=1.02)
    dk.text(s, 9.75, 5.3, 2.8, 1.3, [[("Pair score  ", {"font": HEAD, "color": ORANGE}),
                                     ("A model gets credit only if it answers both plans correctly.", {})]], size=10.5, color=th["ink"], spacing=1.0)

    # ================================================================ 15 SKILLS
    s, th = dk.new("Example", key="skills", tmpl="Process flow (worked example)",
                   title="Five skill families, each targeting a distinct failure mode.",
                   sub="All five are asked about the same kind of sheet, and each embeds its own planted trap.",
                   notes="The five skills, each with an answer format a program can grade and a deliberate trap. Every question ends with the "
                         "same instruction, a final line in the form FINAL ANSWER, so the scorer never has to guess what the model meant.")
    skl = [("shortest_legal_steps", "How many aisle steps from ST to B1?", "an integer", "A shorter route that cuts through a rack, a barrier, or against an arrow."),
           ("rotated_compass_exit", "Which compass direction is the nearest reachable exit?", "one of 8 points", "Assuming north is the top of the page."),
           ("scale_distance_m", "How many metres is the shortest legal path?", "an integer, metres", "Counting cells without converting with the scale bar."),
           ("multi_stop_feasibility", "Can the robot do ST \u2192 B1 \u2192 B2 \u2192 DK within its battery range?", "YES or NO", "A range just under, or just over, the true distance."),
           ("barrier_impact", "If checkpoint C1 closes, which bin becomes unreachable?", "a bin ID or NONE", "A bin that looks cut off but has a second route.")]
    dk.box(s, 0.6, 2.4, 12.13, 0.4, fill=BLACK)
    for lab, x_, w_ in [("Skill", 0.8, 2.4), ("Question, in plain words", 3.3, 4.3), ("Answer", 7.7, 1.8), ("Planted trap", 9.6, 3.1)]:
        dk.text(s, x_, 2.4, w_, 0.4, lab, size=10.5, color="FFFFFF", font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
    y = 2.8
    for i, (sk, q, a, t_) in enumerate(skl):
        dk.box(s, 0.6, y, 12.13, 0.68, fill=th["card"] if i % 2 == 0 else th["bg"])
        dk.text(s, 0.8, y, 2.45, 0.68, sk, size=10, color=ORANGE, font=MONO, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 3.3, y, 4.3, 0.68, q, size=10.5, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE, spacing=0.98)
        dk.text(s, 7.7, y, 1.8, 0.68, a, size=10.5, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 9.6, y, 3.05, 0.68, t_, size=10, color=th["mut"], anchor=MSO_ANCHOR.MIDDLE, spacing=0.98)
        y += 0.68
    dk.chip(s, 0.6, 6.4, "FINAL ANSWER", "every question ends with one line in this form, so a program can grade it without a judge model.", 12.13, th, h=0.45)

    # ================================================================ 16 INTERFACE
    s, th = dk.new("Example", key="interface", tmpl="Wireframes / mock diagrams", mock=True,
                   title="Two interfaces: a command line to operate, a report to review.",
                   sub="No web application is required. An engineer runs commands, then opens one findings report.",
                   notes="This is the interface. Every stage has one command, so each can be rerun alone. The findings report on the right is a "
                         "mock-up built from placeholder numbers; the final report will be generated by the report command from the real "
                         "responses file.")
    dk.box(s, 0.6, 2.4, 6.2, 4.3, fill=TERM, line=th["line"], radius=0.1)
    for i, c in enumerate(["FF5F57", "FEBC2E", "28C840"]):
        dk.box(s, 0.8 + i * 0.22, 2.55, 0.14, 0.14, fill=c, shape=MSO_SHAPE.OVAL)
    cmds = [("factory.cli generate", "Build tasks from a seed"), ("factory.cli verify", "Check hashes, manifest"),
            ("factory.cli rebuild-check", "Rebuild twice, compare bytes"), ("validate.selftest", "Corrupt pictures, expect catches"),
            ("eval.api_eval", "Ask models: C0, C1, C3"), ("eval.report", "Write the findings report")]
    lines = [[("$ python -m <module> [command]", {"color": "7FC4FF"})], [("", {})]]
    for name, desc in cmds:
        lines.append([(f"{name:<26}", {"color": "FFB066"}), (desc, {})])
    dk.text(s, 0.85, 2.9, 5.8, 3.7, lines, size=10.5, color="E8EEF5", font=MONO, spacing=1.45)
    dk.text(s, 0.6, 6.78, 6.2, 0.3, "Surface 1: the command line", size=11, color=th["mut"], font=HEAD)
    dk.box(s, 7.1, 2.4, 5.63, 4.3, fill=TERM, line=th["line"], radius=0.1)
    dk.box(s, 7.1, 2.4, 5.63, 0.42, fill="1B2D44", radius=0.1)
    dk.text(s, 7.3, 2.4, 5.2, 0.42, "results/final/report.html  (mock-up)", size=10, color="9FB0C3", font=MONO, anchor=MSO_ANCHOR.MIDDLE)
    dk.text(s, 7.3, 2.95, 5.2, 0.3, "Findings report: accuracy by condition", size=12, color="FFFFFF", font=HEAD)
    by = 5.7
    for k, m in enumerate(N["models"]):
        gx0 = 7.45 + k * 1.0
        for j, (key, col) in enumerate([("c0", "6B7C93"), ("c1", "4FA3E3"), ("c3", "3DD598")]):
            bh_ = 1.9 * m[key] / 100
            dk.box(s, gx0 + j * 0.24, by - bh_, 0.2, bh_, fill=col)
        dk.text(s, gx0 - 0.05, by + 0.05, 0.9, 0.3, m["short"], size=8, color="9FB0C3", align=PP_ALIGN.LEFT)
    for j, (lab, col) in enumerate([("C0 blind", "6B7C93"), ("C1 picture", "4FA3E3"), ("C3 state", "3DD598")]):
        dk.box(s, 7.3 + j * 1.45, 6.28, 0.14, 0.14, fill=col)
        dk.text(s, 7.5 + j * 1.45, 6.22, 1.3, 0.25, lab, size=8.5, color="9FB0C3")
    dk.text(s, 7.1, 6.78, 5.6, 0.3, "Surface 2: the findings report, opened in any browser", size=11, color=th["mut"], font=HEAD)

    # ================================================================ 17 DEMO
    s, th = dk.new("Demo", key="demo", dark=True, tmpl="Walkthrough demo (required deliverable)",
                   title="Demonstration: from a single seed to a findings report.",
                   sub="Real generation and a real pixel witness. Watch a twin pair flip and a corrupted sheet get caught.",
                   notes="Play the video here. If it does not play, run the commands from the interface slide live. Pause on the twin pair and "
                         "on the self-test, which are the two moments that show the checks working.")
    vx, vy, vw, vh = 0.6, 2.4, 7.6, 4.275
    poster = B.make_poster(ASSETS / "poster_t2w.png", "Demo walkthrough", "seed \u2192 proven floor-plan tasks \u2192 findings  \u00B7  about 4 minutes")
    if args.video and Path(args.video).exists():
        s.shapes.add_movie(str(args.video), Inches(vx), Inches(vy), Inches(vw), Inches(vh), poster_frame_image=str(poster), mime_type="video/mp4")
    else:
        s.shapes.add_picture(str(poster), Inches(vx), Inches(vy), Inches(vw), Inches(vh))
    dk.text(s, 8.65, 2.4, 4, 0.3, "WHAT YOU WILL SEE", size=10, color=ORANGE, font=HEAD)
    chapters = [("0:00", "One seed, one command"), ("0:35", "A generated floor plan, up close"), ("1:15", "The pixel witness rebuilds the answer"),
                ("2:00", "Flip one arrow: the twin pair"), ("2:45", "Corrupt a sheet: it is caught"), ("3:20", "Models: blind, picture, state")]
    y = 2.76
    for ts, label in chapters:
        dk.box(s, 8.65, y, 4.08, 0.6, fill=th["card"], radius=0.1)
        dk.text(s, 8.85, y, 0.8, 0.6, ts, size=13, color=th["accent"], font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 9.6, y, 3.05, 0.6, label, size=11, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        y += 0.65

    # ================================================================ 18 VALIDITY
    s, th = dk.new("Results", key="validity", tmpl="Validation evidence", mock=True,
                   title=f"Pixel-level validation: {va['witness_agree']} of {total} answers confirmed.",
                   sub="Validation is strict: a single disagreement rejects the task, and the checker is itself tested with deliberate corruptions.",
                   notes="The headline validity results, all placeholders until the final run. Every task has all three routes agreeing. The "
                         "self-test corrupts pictures on purpose and every corruption is caught. A fresh rebuild from the seed reproduces "
                         "identical bytes, and no answer leaks into a question. The table shows the same checks per skill, with the largest "
                         "answer class so you can see the answers are balanced.")
    big = [(f"{va['witness_agree']} / {total}", "tasks where truth, solver and pixels agree", th["accent"]),
           (f"{va['selftest_caught']} / {va['selftest_total']}", "deliberate corruptions caught", GREEN),
           (f"{va['rebuild_identical']} / {total}", "pictures identical after a fresh rebuild", th["accent"]),
           (f"{va['answer_leaks']}", "answers leaked into a question", GREEN)]
    for i, (b, l, c) in enumerate(big):
        x = 0.6 + i * 3.08
        stat(dk, s, th, x, 2.35, 2.9, b, l, color=c, size=36)
    dk.box(s, 0.6, 4.1, 12.13, 0.42, fill=BLACK)
    for lab, x_, w_ in [("Skill", 0.8, 3.2), ("Answer", 4.1, 1.5), ("Tasks", 5.7, 1.2), ("Three routes agree", 7.0, 2.2), ("Largest answer share", 9.4, 3.1)]:
        dk.text(s, x_, 4.1, w_, 0.42, lab, size=10.5, color="FFFFFF", font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
    per = total // len(N["skills"])
    y = 4.52
    for i, (sk, v) in enumerate(N["skills"].items()):
        dk.box(s, 0.6, y, 12.13, 0.45, fill=th["card"] if i % 2 == 0 else th["bg"])
        dk.text(s, 0.8, y, 3.2, 0.45, sk, size=10, color=th["ink"], font=MONO, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 4.1, y, 1.5, 0.45, v["answer"], size=10.5, color=th["mut"], anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 5.7, y, 1.2, 0.45, str(per), size=10.5, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 7.0, y, 2.2, 0.45, f"{per} of {per}", size=10.5, color=GREEN, font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
        note = " (by design: twins)" if v["answer"] == "yes/no" else ""
        dk.text(s, 9.4, y, 3.2, 0.45, f"{v['prior']}%{note}", size=10.5, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        y += 0.45
    dk.text(s, 0.6, 6.82, 12.1, 0.25, "Source: results/final/summary.json, selftest.json and the audit log (placeholders until the final run).", size=9.5, color=th["mut"])

    # ================================================================ 19 MODELS
    s, th = dk.new("Results", key="models", tmpl="Validation evidence (model evaluation)", mock=True,
                   title=f"Frontier models score under half: {cl['c1']}% and {ge['c1']}%.",
                   sub="Accuracy by condition on the full question set. A guess at the most common answer scores about " + f"{prior}%.",
                   notes="The main model result, placeholders for now. Grey is blind accuracy, blue is with the picture, green is with the "
                         "extracted state as text. The frontier models land in the diagnostic range of twenty to seventy percent. "
                         "The gap between blue and green is the perception gap: given the structure as text, the same models do far better.")
    ybase, hmax = 6.2, 3.1
    for pct in (0, 50, 100):
        yy = ybase - hmax * pct / 100
        dk.box(s, 0.6, yy, 8.3, 0.01, fill=th["line"])
        dk.text(s, 0.0, yy - 0.12, 0.55, 0.24, f"{pct}%", size=8.5, color=th["mut"], align=PP_ALIGN.RIGHT)
    yp = ybase - hmax * prior / 100
    pl_ = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(0.6), Inches(yp), Inches(8.9), Inches(yp))
    pl_.line.color.rgb = rgb(RED); pl_.line.width = Pt(1.25); pl_.line.dash_style = MSO_LINE.DASH
    lg = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(5.95), Inches(2.5), Inches(6.35), Inches(2.5))
    lg.line.color.rgb = rgb(RED); lg.line.width = Pt(1.25); lg.line.dash_style = MSO_LINE.DASH
    dk.text(s, 6.45, 2.37, 2.6, 0.25, f"most common answer: {prior}%", size=9.5, color=th["mut"])
    for k, m in enumerate(N["models"]):
        gx0 = 0.75 + k * 1.65
        for j, (key, col) in enumerate([("c0", GREY), ("c1", BLUE), ("c3", GREEN)]):
            bh_ = hmax * m[key] / 100
            bx = gx0 + j * 0.47
            dk.box(s, bx, ybase - bh_, 0.42, bh_, fill=col, radius=0.03)
            dk.text(s, bx - 0.1, ybase - bh_ - 0.25, 0.62, 0.22, f"{m[key]}", size=10, color=th["ink"], font=NUM, bold=True, align=PP_ALIGN.CENTER)
        dk.text(s, gx0 - 0.1, ybase + 0.07, 1.6, 0.4, m["name"], size=9, color=th["ink"], font=HEAD, align=PP_ALIGN.CENTER, spacing=0.92)
    dk.text(s, 0.75, 6.72, 3.3, 0.22, "Frontier (Kaggle Benchmarks)", size=9, color=th["accent"], font=HEAD)
    dk.text(s, 4.1, 6.72, 4.8, 0.22, "Open weights (Kaggle, 2 \u00D7 T4)", size=9, color=ORANGE, font=HEAD)
    for j, (lab, col) in enumerate([("C0 blind", GREY), ("C1 picture", BLUE), ("C3 state as text", GREEN)]):
        dk.box(s, 0.75 + j * 1.7, 2.42, 0.16, 0.16, fill=col, radius=0.03)
        dk.text(s, 0.98 + j * 1.7, 2.37, 1.5, 0.25, lab, size=9.5, color=th["mut"])
    cards = [(f"+{cl['c1'] - cl['c0']}", "points: the picture helps", f"C1 minus C0 for {cl['short']}. The picture is needed.", BLUE),
             (f"+{cl['c3'] - cl['c1']}", "points: seeing is the bottleneck", f"C3 minus C1 for {cl['short']}. Reasoning is mostly fine.", ORANGE),
             ("20\u201370%", "both frontier models sit in range", f"{cl['c1']}% and {ge['c1']}%: hard but not hopeless.", GREEN)]
    y = 2.4
    for big_, head, sub_, col in cards:
        dk.box(s, 9.2, y, 3.53, 1.4, fill=th["card"], radius=0.12)
        dk.box(s, 9.2, y, 0.07, 1.4, fill=col)
        dk.text(s, 9.45, y + 0.08, 3.1, 0.55, big_, size=26, color=col, font=NUM, bold=True)
        dk.text(s, 9.45, y + 0.68, 3.2, 0.3, head, size=11.5, color=th["ink"], font=HEAD)
        dk.text(s, 9.45, y + 0.98, 3.2, 0.4, sub_, size=9.5, color=th["mut"], spacing=1.0)
        y += 1.5

    # ================================================================ 20 SKILLS AND TIERS
    s, th = dk.new("Results", key="skillcurve", tmpl="Validation evidence (variation)", mock=True,
                   title="Accuracy falls with each tier; the rotated compass is hardest.",
                   sub="Accuracy with the picture (C1) for the two frontier models. The white tick is a guess at the most common answer.",
                   notes="Left: accuracy by skill. The rotated compass is the hardest because the model must override the habit that north is "
                         "the top of the page. Right: accuracy by tier. Both models fall steadily from tier one to tier three, which is the "
                         "monotonic difficulty curve we wanted. The placeholders will be replaced by the final run.")
    dk.text(s, 0.6, 2.35, 6, 0.3, "BY SKILL", size=10, color=ORANGE, font=HEAD)
    for j, (lab, col) in enumerate([(cl["name"], BLUE), (ge["name"], LBLUE)]):
        dk.box(s, 3.4 + j * 1.8, 2.4, 0.16, 0.16, fill=col, radius=0.03)
        dk.text(s, 3.63 + j * 1.8, 2.35, 1.6, 0.25, lab, size=9.5, color=th["mut"])
    y = 2.8
    for sk, v in N["skills"].items():
        dk.text(s, 0.6, y + 0.04, 2.6, 0.5, sk, size=10, color=th["ink"], font=MONO, anchor=MSO_ANCHOR.MIDDLE)
        for j, (key, col) in enumerate([("claude", BLUE), ("gemini", LBLUE)]):
            hbar(dk, s, th, 3.3, y + j * 0.3, 3.4, v[key], col, h=0.24, fmt="{:.0f}%")
        tx = 3.3 + 3.4 * v["prior"] / 100
        dk.box(s, tx - 0.01, y - 0.04, 0.025, 0.64, fill="FFFFFF")
        y += 0.78
    dk.text(s, 3.3, 6.72, 4.5, 0.25, "\u2503 most common answer in that skill", size=9, color=th["mut"])
    dk.text(s, 8.2, 2.35, 4.5, 0.3, "BY DIFFICULTY TIER", size=10, color=ORANGE, font=HEAD)
    ybase = 5.65
    for t in range(3):
        x0 = 8.45 + t * 1.45
        for j, (key, col) in enumerate([("claude", BLUE), ("gemini", LBLUE)]):
            v = N["tiers"][key][t]
            bh_ = 2.6 * v / 100
            dk.box(s, x0 + j * 0.5, ybase - bh_, 0.44, bh_, fill=col, radius=0.03)
            dk.text(s, x0 + j * 0.5 - 0.1, ybase - bh_ - 0.25, 0.64, 0.22, f"{v}%", size=10, color=th["ink"], font=NUM, bold=True, align=PP_ALIGN.CENTER)
        dk.text(s, x0 - 0.05, ybase + 0.07, 1.1, 0.25, f"Tier {t + 1}", size=10.5, color=th["ink"], font=HEAD, align=PP_ALIGN.CENTER)
    for t, lab in enumerate(["8\u00D78, 1\u20132 hazards", "10\u00D710, 2\u20133 hazards", "12\u00D712, 3\u20135 hazards"]):
        dk.text(s, 8.4 + t * 1.45, ybase + 0.34, 1.35, 0.4, lab, size=8.5, color=th["mut"], align=PP_ALIGN.CENTER, spacing=0.95)

    # ================================================================ 21 TWINS + ERRORS
    s, th = dk.new("Results", key="twins", tmpl="Validation evidence (twins and errors)", mock=True,
                   title="Twin-pair analysis: models often answer both plans alike.",
                   sub="A twin pair differs by one edit. A model that genuinely reads the picture should answer the two plans differently.",
                   notes="Pair accuracy is the share of twin pairs where the model got both sheets right. Collapse is the share where it gave "
                         "the same answer to both, which means it did not use the picture. The nuisance flip rate shows brittleness: how often "
                         "the answer changes when only theme, border, JPEG quality or sheet rotation changes. On the right, what the wrong "
                         "answers were: the largest share is the planted decoy, the tempting but wrong answer we designed in.")
    dk.text(s, 0.6, 2.35, 6, 0.3, "TWINS AND NUISANCE COPIES, BY MODEL", size=10, color=ORANGE, font=HEAD)
    dk.box(s, 0.6, 2.7, 7.0, 0.42, fill=BLACK)
    for lab, x_, w_ in [("Model", 0.8, 2.2), ("Pair accuracy", 3.0, 1.4), ("Collapse", 4.5, 1.2), ("Nuisance flip", 5.8, 1.7)]:
        dk.text(s, x_, 2.7, w_, 0.42, lab, size=10.5, color="FFFFFF", font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
    y = 3.12
    for i, m in enumerate(N["models"]):
        dk.box(s, 0.6, y, 7.0, 0.46, fill=th["card"] if i % 2 == 0 else th["bg"])
        dk.text(s, 0.8, y, 2.2, 0.46, m["name"], size=10.5, color=th["ink"], font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 3.0, y, 1.4, 0.46, f"{m['pair']}%", size=12, color=th["accent"], font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 4.5, y, 1.2, 0.46, f"{m['collapse']}%", size=12, color=RED, font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 5.8, y, 1.7, 0.46, f"{m['flip']}%", size=12, color=AMBER, font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        y += 0.46
    dk.chip(s, 0.6, 5.62, "Pair accuracy", "both plans of a twin pair answered correctly.", 7.0, th, h=0.36)
    dk.chip(s, 0.6, 6.04, "Collapse", "the same answer given to both plans.", 7.0, th, h=0.36)
    dk.chip(s, 0.6, 6.46, "Nuisance flip", "the answer changed after only a theme, border, JPEG or rotation edit.", 7.0, th, h=0.36)
    dk.text(s, 8.1, 2.35, 4.6, 0.3, f"WHAT {cl['short'].upper()}'S WRONG ANSWERS WERE", size=10, color=ORANGE, font=HEAD)
    ecol = {"planted_decoy": RED, "wrong": GREY, "off_by_one": AMBER, "near_miss": LBLUE, "unparsed": "5F6E85"}
    elab = {"planted_decoy": "Took the planted decoy", "wrong": "Wrong in another way", "off_by_one": "Off by one step",
            "near_miss": "Near miss", "unparsed": "Could not be parsed"}
    x = 8.1
    for k, v in N["errors"].items():
        w_ = 4.63 * v / 100
        dk.box(s, x, 2.75, w_, 0.5, fill=ecol[k])
        x += w_
    y = 3.5
    for k, v in N["errors"].items():
        dk.box(s, 8.1, y + 0.06, 0.18, 0.18, fill=ecol[k], radius=0.03)
        dk.text(s, 8.4, y, 3.2, 0.3, elab[k], size=11, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 11.6, y, 1.1, 0.3, f"{v}%", size=12, color=th["ink"], font=NUM, bold=True, align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
        y += 0.4
    dk.box(s, 8.1, 5.7, 4.63, 1.1, fill=th["card"], radius=0.1)
    dk.box(s, 8.1, 5.7, 0.07, 1.1, fill=RED)
    dk.text(s, 8.35, 5.78, 4.3, 1.0, [[("Reading it  ", {"font": HEAD, "color": RED}),
                                         ("The largest single error is the decoy we planted, such as taking north as page-up. The models follow the plausible wrong trace.", {})]],
            size=10.5, color=th["ink"], spacing=1.0)

    # ================================================================ 22 CAUSAL ABLATIONS
    d_n = ab["north_up"] - ab["north_rotated"]
    s, th = dk.new("Results", key="causes", tmpl="Validation evidence (why models fail)", mock=True,
                   title=f"Causal ablation: turning the north arrow costs {d_n} points.",
                   sub="Controlled changes show why a model fails, not merely that it does.",
                   notes="Three controlled experiments, placeholders for now. First, the same compass-exit questions with north up versus north "
                         "turned: accuracy collapses, so models assume north is the top of the page. Second, the distance questions with a "
                         "fully labelled scale bar versus one with half its ticks removed. Third, more image pixels barely help the open "
                         "models, so the failure is not simply downsampling.")
    panels = [("Compass orientation", f"Compass-exit questions, {cl['short']} with the picture",
               [("North up", ab["north_up"], BLUE), ("North turned", ab["north_rotated"], RED)],
               "When the compass rose is turned, models fall back on \u201Cnorth is the top of the page\u201D. PlanProof reported the same habit."),
              ("Scale bar", f"Distance-in-metres questions, {cl['short']} with the picture",
               [("Labelled ticks", ab["scale_labelled"], BLUE), ("Half unlabelled", ab["scale_unlabelled"], RED)],
               "With half the ticks removed the model must calibrate from the bar length. Many guess instead."),
              ("Image resolution", "Open models, low versus high pixel budget",
               [(["Qwen", "low"], ab["qwen_low_res"], GREY), (["Qwen", "high"], ab["qwen_high_res"], BLUE), (["Gemma", "low"], ab["gemma_low_res"], GREY), (["Gemma", "high"], ab["gemma_high_res"], BLUE)],
               "More pixels help a few points. The failure is in following the aisles, not in squinting.")]
    for i, (head, sub_, items, take) in enumerate(panels):
        x = 0.6 + i * 4.1
        dk.box(s, x, 2.4, 3.9, 4.45, fill=th["card"], radius=0.12)
        dk.text(s, x + 0.22, 2.52, 3.5, 0.3, head, size=13.5, color=th["ink"], font=HEAD)
        dk.text(s, x + 0.22, 2.84, 3.5, 0.4, sub_, size=9.5, color=th["mut"], spacing=0.95)
        bw_ = 0.62 if len(items) <= 2 else 0.5
        gap_ = 0.5 if len(items) <= 2 else 0.2
        total_w = len(items) * bw_ + (len(items) - 1) * gap_
        vbars(dk, s, th, x + (3.9 - total_w) / 2, 5.25, 1.7, items, bw=bw_, gap=gap_, label_size=9)
        dk.text(s, x + 0.22, 5.85, 3.5, 0.95, take, size=10, color=th["ink"], spacing=1.0)

    # ================================================================ 23 PRODUCT
    s, th = dk.new("Results", key="product", tmpl="Opportunity: practical impact", mock=True,
                   title="Each validated task is also a training environment.",
                   sub="Because every answer is machine-checkable, the same tasks can train and reward models, not only evaluate them.",
                   notes="This is the product angle. Each validated task is exported as an environment with a reward function, and as a worked "
                         "solution built from the stored intermediate steps. The shaped reward gives partial credit only to near misses and "
                         "never to the planted decoy, so a model cannot learn to take the tempting wrong trace. A datasheet records the limits.")
    prod = [("envs.jsonl", f"{N['product']['envs']} environments", "Prompt, picture hash, reward rule and difficulty for each task.", BLUE),
            ("verifier.py", "standalone reward", "Returns 1.0 for the right answer, 0.0 otherwise. A shaped mode gives 0.5 to near misses and keeps decoys at 0.0.", BLUE),
            ("sft.jsonl", f"{N['product']['sft']} worked solutions", "Step-by-step traces built from stored intermediate values; each is checked to score 1.0.", ORANGE),
            ("DATASHEET.md", "what it is and is not", "Counts, checks, and known limits, written for a data buyer.", GREEN)]
    for i, (f, head, body, col) in enumerate(prod):
        x = 0.6 + i * 3.08
        dk.box(s, x, 2.4, 2.9, 2.55, fill=th["card"], radius=0.12)
        dk.box(s, x, 2.4, 2.9, 0.08, fill=col)
        dk.text(s, x + 0.2, 2.62, 2.55, 0.3, f, size=12, color=col, font=MONO, bold=True)
        dk.text(s, x + 0.2, 3.02, 2.55, 0.4, head, size=14, color=th["ink"], font=HEAD, spacing=0.95)
        dk.text(s, x + 0.2, 3.5, 2.55, 1.4, body, size=10.5, color=th["mut"], spacing=1.02)
    dk.text(s, 0.6, 5.1, 6, 0.3, "THE SHAPED REWARD, BY EXAMPLE", size=10, color=ORANGE, font=HEAD)
    for i, (lab, val, col) in enumerate([("Right answer", "1.0", GREEN), ("Near miss, such as off by one", "0.5", AMBER),
                                         ("The planted decoy", "0.0", RED), ("Any other answer", "0.0", RED)]):
        x = 0.6 + i * 3.08
        dk.box(s, x, 5.42, 2.9, 0.55, fill=th["card"], radius=0.08)
        dk.box(s, x, 5.42, 0.07, 0.55, fill=col)
        dk.text(s, x + 0.2, 5.42, 1.95, 0.55, lab, size=10.5, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE, spacing=0.95)
        dk.text(s, x + 2.1, 5.42, 0.7, 0.55, val, size=18, color=col, font=NUM, bold=True, align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
    dk.box(s, 0.6, 6.12, 12.13, 0.8, fill=th["card"], radius=0.1)
    dk.box(s, 0.6, 6.12, 0.07, 0.8, fill=GREEN)
    dk.text(s, 0.85, 6.12, 11.7, 0.8, [[("Practical impact  ", {"font": HEAD, "color": GREEN}),
                                          ("Models that read floor plans better are safer assistants for robot routing and emergency egress planning. Results also browse in Innodata\u2019s own redlite viewer through a small adapter.", {})]],
            size=11, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE, spacing=1.0)

    # ================================================================ 24 TECHNOLOGIES
    s, th = dk.new("Stack & cost", key="tech", tmpl="Technologies to be used in the solution",
                   title="Open technology stack, with all models and ideas disclosed.",
                   sub="Four layers, listed in full as the submission guide requires.",
                   notes="Everything we used, in four layers: generation, verification, evaluation with the five models, and the ideas we reused "
                         "from earlier hackathon projects, each credited by name.")
    layers = [("Generation", BLUE, ["Python 3.12", "matplotlib (Agg renderer)", "NumPy", "NetworkX (graphs)", "Pillow"]),
              ("Verification", BLUE, ["Pixel witness in NumPy, with a glyph matcher for labels", "Perceptual hash (dHash) for near-duplicates", "pytest", "Docker CPU rebuild check", "SHA-256 manifest"]),
              ("Models under test (5)", ORANGE, [f"{m['name']}  \u00B7  {m['kind']}" for m in N["models"]] + ["via Kaggle Benchmarks, Google AI Studio, Hugging Face transformers"]),
              ("Ideas we reused", GREEN, ["PlanProof: pixel witness, self-test, audit, rotated compass", "PanelProof: C0 / C1 / C3 conditions", "PixelProof: twins, collapse, resolution sweep", "Lost The Plot: data first, steps, training export"])]
    for i, (head, col, items) in enumerate(layers):
        x = 0.6 + i * 3.08
        dk.box(s, x, 2.45, 2.9, 4.4, fill=th["card"], radius=0.12)
        dk.box(s, x, 2.45, 2.9, 0.08, fill=col)
        dk.text(s, x + 0.2, 2.65, 2.55, 0.5, head, size=13.5, color=th["ink"], font=HEAD, spacing=0.95)
        y = 3.3
        for it in items:
            dk.box(s, x + 0.2, y + 0.07, 0.08, 0.08, fill=col, shape=MSO_SHAPE.OVAL)
            dk.text(s, x + 0.4, y, 2.35, 0.55, it, size=10.5, color=th["ink"], spacing=1.0)
            y += 0.6 if len(it) > 28 else 0.45

    # ================================================================ 25 COST
    c = N["cost"]
    s, th = dk.new("Stack & cost", key="cost", tmpl="Estimated implementation cost", mock=True,
                   title="Implementation cost: no spend beyond a laptop and free quotas.",
                   sub="Generation and checking run on a CPU. Model calls use free Kaggle and Google AI Studio quotas, cached to disk.",
                   notes="Cost is small. Generating and verifying the full set takes about half an hour on a laptop CPU. The model calls use free "
                         "quotas, and every reply is cached so a rerun does not call the models again. All timings here are placeholders.")
    tiles = [(f"{total}", "tasks generated", f"in about {c['gen_min']} minutes on a laptop CPU", th["accent"]),
             (f"{c['frontier_calls'] + c['open_calls']:,}", "model calls", f"{c['frontier_calls']:,} frontier + {c['open_calls']:,} open-weight", th["accent"]),
             (f"${c['spend_usd']}", "model spend", "free quotas; the cache makes reruns free", GREEN),
             (f"{c['gpu_hours']} h", "free GPU time", "Kaggle 2 \u00D7 T4 for the open models", th["accent"])]
    for i, (b, l, sub_, col) in enumerate(tiles):
        x = 0.6 + i * 3.08
        dk.box(s, x, 2.4, 2.9, 1.95, fill=th["card"], radius=0.12)
        dk.text(s, x + 0.22, 2.5, 2.5, 0.8, b, size=38, color=col, font=NUM, bold=True)
        dk.text(s, x + 0.22, 3.3, 2.5, 0.3, l, size=13, color=th["ink"], font=HEAD)
        dk.text(s, x + 0.22, 3.62, 2.5, 0.7, sub_, size=10.5, color=th["mut"], spacing=1.0)
    dk.text(s, 0.6, 4.62, 6, 0.3, "WHERE THE TIME GOES (MINUTES)", size=10, color=ORANGE, font=HEAD)
    stagesc = [("Generate", c["gen_min"], BLUE), ("Verify from pixels", c["verify_min"], BLUE), ("Self-test", c["selftest_min"], BLUE),
               ("Frontier model runs", c["frontier_eval_min"], ORANGE), ("Open-model runs", c["open_eval_min"], ORANGE)]
    y = 4.98
    for name, v, col in stagesc:
        dk.text(s, 0.6, y, 2.6, 0.3, name, size=10.5, color=th["mut"])
        dk.box(s, 3.2, y + 0.02, 5.2, 0.26, fill=th["card"], radius=0.05)
        dk.box(s, 3.2, y + 0.02, max(0.08, 5.2 * v / max(x_[1] for x_ in stagesc)), 0.26, fill=col, radius=0.05)
        dk.text(s, 8.5, y, 0.8, 0.3, str(v), size=11, color=th["ink"], font=NUM, bold=True)
        y += 0.37
    dk.box(s, 9.5, 4.62, 3.23, 2.2, fill=th["card"], radius=0.12)
    dk.text(s, 9.72, 4.75, 2.8, 0.3, "WHAT YOU NEED TO RUN IT", size=10, color=ORANGE, font=HEAD)
    dk.text(s, 9.72, 5.1, 2.85, 1.7, ["Python 3.12", "Docker (rebuild check only)", "A free Kaggle account", "A free AI Studio key"], size=11, color=th["ink"], spacing=1.3)

    # ================================================================ 26 LIMITS + NEXT
    s, th = dk.new("Next steps", key="limits", tmpl="Honest limitations and plan",
                   title="Current limitations and planned next steps.",
                   sub="Known gaps are stated openly, each paired with a planned remedy.",
                   notes="Four gaps, stated plainly. The sheets are synthetic, so real warehouse plans may differ. Aisles sit on a square grid, "
                         "while real plans are free-form. Marker labels are read by a small glyph matcher tuned to our font. And the frontier "
                         "results rest on two models and free quotas. The plan on the right addresses them in order.")
    dk.text(s, 0.6, 2.35, 5.8, 0.3, "KNOWN GAPS", size=10, color=RED, font=HEAD)
    gaps = [("Synthetic sheets only", "No real warehouse plans were tested. All sheets are generated CAD-style drawings."),
            ("Square grid", "Aisles sit on a square grid, while real plans are free-form."),
            ("Font-bound witness", "Marker labels use a glyph matcher tuned to our fonts."),
            ("Two frontier models", "Run on free quotas. More models would firm up the ranking.")]
    y = 2.7
    for h_, t_ in gaps:
        dk.box(s, 0.6, y, 5.9, 0.9, fill=th["card"], radius=0.1)
        dk.box(s, 0.6, y, 0.07, 0.9, fill=RED)
        dk.text(s, 0.85, y + 0.1, 5.5, 0.3, h_, size=12.5, color=th["ink"], font=HEAD)
        dk.text(s, 0.85, y + 0.42, 5.55, 0.5, t_, size=10, color=th["mut"], spacing=1.0)
        y += 1.0
    dk.text(s, 6.9, 2.35, 5.8, 0.3, "NEXT, IN ORDER", size=10, color=GREEN, font=HEAD)
    nxt = [("1", "Run the full evaluation", "Freeze the seeds, run every condition, and replace the placeholder numbers."),
           ("2", "Add a held-out real set", "Hand-check a few real floor plans to test how far the findings carry over."),
           ("3", "Train on the pack", "Fine-tune a small model on the worked solutions, then re-run the benchmark."),
           ("4", "Add a second family", "A P&ID piping family is built separately and would share this core.")]
    y = 2.7
    for b, h_, t_ in nxt:
        dk.box(s, 6.9, y, 5.83, 0.9, fill=th["card"], radius=0.1)
        dk.text(s, 7.1, y, 0.5, 0.9, b, size=22, color=GREEN, font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 7.65, y + 0.1, 4.9, 0.3, h_, size=12.5, color=th["ink"], font=HEAD)
        dk.text(s, 7.65, y + 0.42, 4.95, 0.5, t_, size=10, color=th["mut"], spacing=1.0)
        y += 1.0

    # ================================================================ 27 DELIVERABLES
    s, th = dk.new("Next steps", key="deliver", tmpl="Requirements of the hackathon (deliverables)",
                   title="Deliverables mapped to the judging criteria.",
                   sub="The required deliverables, and the slides that provide evidence for each weighted criterion.",
                   notes="The deliverables the guide asks for, each with its location. At the bottom, the five weighted judging criteria for Track 2 "
                         "and the slides that answer each one. Items marked as planned are produced by the final run.")
    dl = [("Runnable source code", "task2/warehouse_route/: gen/, validate/, eval/, factory/, tests/"),
          ("Sample outputs", "tasks/final/: pictures, tasks.jsonl, manifest.json with SHA-256"),
          ("Validation evidence", "evidence/: pytest, self-test, audit and rebuild logs"),
          ("Technical explanation", "TECHNICAL.md: design, assumptions, reused ideas, models"),
          ("Walkthrough demo", "the recorded video is attached with the submission")]
    y = 2.35
    for h_, t_ in dl:
        dk.box(s, 0.6, y, 7.2, 0.62, fill=th["card"], radius=0.1)
        dk.box(s, 0.78, y + 0.14, 0.34, 0.34, fill=GREEN, shape=MSO_SHAPE.OVAL)
        dk.text(s, 0.78, y + 0.14, 0.34, 0.34, "\u2713", size=12, color="FFFFFF", font=SYM, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 1.3, y + 0.05, 6.4, 0.28, h_, size=12, color=th["ink"], font=HEAD)
        dk.text(s, 1.3, y + 0.34, 6.4, 0.25, t_, size=9.5, color=th["mut"])
        y += 0.7
    dk.text(s, 8.2, 2.35, 4.5, 0.3, "REPRODUCE", size=10, color=ORANGE, font=HEAD)
    dk.box(s, 8.2, 2.68, 4.53, 1.75, fill=TERM, line=th["line"], radius=0.1)
    dk.text(s, 8.4, 2.78, 4.2, 1.6, ["pip install -r requirements.txt", "python -m factory.cli generate", "python -m factory.cli verify",
                                    "python -m factory.cli rebuild-check", "python -m validate.selftest"], size=10.5, color="E8EEF5", font=MONO, spacing=1.3)
    dk.text(s, 8.2, 4.6, 4.5, 0.3, "MODELS DECLARED", size=10, color=ORANGE, font=HEAD)
    dk.text(s, 8.2, 4.92, 4.5, 1.2, [m["name"] for m in N["models"]], size=9.5, color=th["ink"], font=MONO, spacing=1.15)
    crit = [("Working implementation", "25%", ["flow", "interface", "deliver"]),
            ("Accuracy and validation", "25%", ["routes", "gauntlet", "validity"]),
            ("Meaningful variation", "20%", ["skills", "twin", "skillcurve"]),
            ("Originality and judgement", "15%", ["cond", "causes", "isolation"]),
            ("Practical impact", "15%", ["problem", "models", "product"])]
    for i, (name, wt, keys) in enumerate(crit):
        x = 0.6 + i * 2.45
        dk.box(s, x, 6.1, 2.3, 0.88, fill=th["card"], line=th["line"], radius=0.08)
        dk.text(s, x + 0.12, 6.1, 2.1, 0.88,
                [[(name, {"font": HEAD, "size": 9.5}), ("  " + wt, {"font": NUM, "size": 9.5, "color": ORANGE})],
                 [("slides " + ", ".join(str(n_) for n_ in sorted(dk.num[k] for k in keys)), {"size": 9, "color": th["mut"]})]],
                color=th["ink"], anchor=MSO_ANCHOR.MIDDLE, spacing=0.95)

    # ================================================================ 28 THANK YOU
    ty = dk.prs.slides.add_slide(dk.blank)
    ty.shapes.add_picture(str(ASSETS / "bg_end.png"), 0, 0, width=dk.prs.slide_width, height=dk.prs.slide_height)
    ty.notes_slide.notes_text_frame.text = "Thank you. Questions are welcome; the appendix has one task bundle opened up, the self-test, and a glossary."
    dk.num["thanks"] = len(dk.prs.slides)

    # ================================================================ APPENDIX A
    s, th = dk.new("Appendix", key="appA", tmpl="Appendix A: anatomy of a task bundle",
                   title="Appendix A: anatomy of a task bundle.",
                   sub="The layout and fields below are what the factory writes for every run (factory/runner.py).",
                   notes="Backup slide. The bundle layout and the fields of one task record, taken from the runner code.")
    dk.box(s, 0.6, 2.4, 5.6, 4.4, fill=TERM, line=th["line"], radius=0.1)
    tree = [("tasks/final/", "7FC4FF"), ("  images/      pictures the model sees", "E8EEF5"), ("  clean/       pictures the witness reads", "E8EEF5"),
            ("  data/        floor-plan data, one JSON each", "E8EEF5"), ("  tasks.jsonl  question, answer, steps", "E8EEF5"),
            ("  manifest.json  counts, funnel, SHA-256", "E8EEF5")]
    yy = 2.6
    for t_, col in tree:
        dk.text(s, 0.85, yy, 5.2, 0.3, t_, size=11, color=col, font=MONO, bold=(col == "7FC4FF"))
        yy += 0.38
    dk.text(s, 0.85, 5.05, 5.2, 0.3, "MANIFEST FIELDS", size=9.5, color="FFB066", font=HEAD)
    dk.text(s, 0.85, 5.35, 5.2, 1.4, ["family, seed, accepted_tasks", "variant_counts, skill_counts, tier_counts", "rejection_funnel", "tasks_jsonl_sha256"],
            size=10.5, color="E8EEF5", font=MONO, spacing=1.35)
    fields = [("task_id, seed", "which task, and the seed that rebuilds it"), ("tier, skill", "difficulty tier 1\u20133 and one of five skills"),
              ("question, answer_type", "the text asked, and the answer format"), ("ref_answer", "the proven reference answer"),
              ("steps, decoy_answers", "intermediate values and the planted wrong answers"),
              ("variant, twin_group, nuisance_kind", "base, twin or nuisance copy, and its pair"),
              ("c3_state, image_sha256", "the extracted state for C3, and the picture hash")]
    y = 2.4
    for k, v in fields:
        dk.box(s, 6.5, y, 6.23, 0.56, fill=th["card"], radius=0.08)
        dk.text(s, 6.7, y, 2.6, 0.56, k, size=9.5, color=ORANGE, font=MONO, bold=True, anchor=MSO_ANCHOR.MIDDLE, spacing=0.95)
        dk.text(s, 9.35, y, 3.3, 0.56, v, size=10, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE, spacing=0.98)
        y += 0.63

    # ================================================================ APPENDIX B (real self-test file)
    st_path = WR / "evidence" / "selftest.json"
    st = json.loads(st_path.read_text(encoding="utf-8")) if st_path.exists() else None
    muts = [("erase_hazard", "Erase one hazard barrier"), ("add_fake_rack", "Insert a fake rack block"),
            ("flip_chevron", "Reverse a one-way arrow"), ("rotate_compass", "Rotate the compass rose"),
            ("corrupt_scale_bar", "Shrink the scale bar"), ("swap_markers", "Swap two marker badges")]
    if st:
        caught, tot, ntask = st["mutations_caught"], st["total_mutations"], st["clean_tasks"]
        all_ok = caught == tot
        sub_b = f"Real result from evidence/selftest.json: {caught} of {tot} corruptions caught, on {ntask} clean tasks."
        by = {k: (v["caught"], v["total"]) for k, v in st["by_mutation_type"].items()}
    else:
        all_ok, sub_b, by = False, "Self-test file not found; run validate.selftest to produce it.", {k: (0, 0) for k, _ in muts}
    s, th = dk.new("Appendix", key="appB", tmpl="Appendix B: the self-test",
                   title="Appendix B: the checker catches every deliberate corruption." if all_ok else "Appendix B: self-test results by corruption type.",
                   sub=sub_b,
                   notes="Backup slide. The six corruption types are the real ones in the self-test code, and the counts come from the real "
                         "evidence file, not from placeholders. Each corruption edits the picture but keeps the old answer key, and the witness "
                         "must object.")
    for i, (k, d_) in enumerate(muts):
        x, y = 0.6 + (i % 3) * 4.1, 2.45 + (i // 3) * 2.2
        caught_k, tot_k = by.get(k, (0, 0))
        okc = GREEN if caught_k == tot_k and tot_k else AMBER
        dk.box(s, x, y, 3.9, 2.0, fill=th["card"], radius=0.12)
        dk.box(s, x, y, 3.9, 0.08, fill=okc)
        dk.text(s, x + 0.22, y + 0.2, 3.5, 0.3, k, size=12, color=ORANGE, font=MONO, bold=True)
        dk.text(s, x + 0.22, y + 0.6, 3.5, 0.5, d_, size=11.5, color=th["ink"], spacing=1.0)
        dk.text(s, x + 0.22, y + 1.2, 1.9, 0.6, f"{caught_k} / {tot_k}", size=26, color=okc, font=NUM, bold=True)
        dk.text(s, x + 2.1, y + 1.35, 1.7, 0.4, "caught", size=11, color=th["mut"])

    # ================================================================ APPENDIX C
    s, th = dk.new("Appendix", key="appC", tmpl="Appendix C: glossary",
                   title="Appendix C: glossary of terms.",
                   sub="Each term is also defined where it first appears in the deck.",
                   notes="Backup slide. A one-line meaning for every term used in the deck.")
    gl = [("AMR", "An autonomous mobile robot that drives itself along warehouse aisles."),
          ("Pixel witness", "A checker that reads only the PNG and rebuilds the answer."),
          ("Three routes", "Generator truth, independent solver and pixel witness."),
          ("Twin", "A second sheet with one edit that flips the answer to the same question."),
          ("Nuisance copy", "A copy that changes only theme, border, JPEG or rotation, so the answer must not change."),
          ("C0 / C1 / C3", "Blind, picture, and extracted-state-as-text conditions."),
          ("Pair accuracy", "Both sheets of a twin pair answered correctly."),
          ("Collapse", "The same answer given to both sheets of a twin pair."),
          ("Tier", "A difficulty level, 1 to 3, set by grid size, hazards, arrows and styling."),
          ("Decoy", "A tempting wrong answer planted on purpose."),
          ("Chevron", "A one-way arrow cell that may only be entered along its direction."),
          ("Self-test", "Deliberate picture corruptions the witness must catch.")]
    for i, (term, mean) in enumerate(gl):
        x, y = 0.6 + (i % 2) * 6.15, 2.35 + (i // 2) * 0.76
        dk.box(s, x, y, 5.95, 0.68, fill=th["card"], radius=0.08)
        dk.text(s, x + 0.2, y, 1.6, 0.68, term, size=11, color=ORANGE, font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, x + 1.8, y, 4.0, 0.68, mean, size=10, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE, spacing=1.0)

    # ---- trackers
    counts = Counter(sec for _, sec, _, _ in dk.trackers)
    for s_, sec, th_, ty_ in dk.trackers:
        dk.tracker(s_, sec, th_, ty_, counts)
    out = ROOT / "ppt" / "Track2_WarehouseRoute_Deck.pptx"
    dk.prs.save(out)
    print("saved", out, "slides:", len(dk.prs.slides))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", default="[Team name]")
    ap.add_argument("--leader", default="[Team leader]")
    ap.add_argument("--video", default=None, help="path to demo .mp4 to embed on the demo slide")
    ap.add_argument("--final", action="store_true", help="hide the MOCKUP NUMBERS tags (use only with real numbers)")
    build(ap.parse_args())
