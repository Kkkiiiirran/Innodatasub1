"""Build the animated walkthrough deck for the PipingFlow video (Track 2).

Each scene is one slide made of "beats". A beat is one spoken sentence group plus the shapes that appear while it is
spoken. Shapes are named b<beat>_<what>; render_video_t2.py reads those names to add the entrance animations, and
reads ppt/video/script.json for the narration.

    python ppt/build_video_t2.py [--team "Line of Sight"] [--leader "Kiranpreet Kaur"]

Output: ppt/video/PipingFlow_Video.pptx and ppt/video/script.json
Numbers come from ppt/task2_numbers.json (run ppt/fill_t2_numbers.py first).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ["DECK_THEME"] = "t2dark"          # must be set before build_deck is imported
import build_deck as B  # noqa: E402
import build_deck_t2 as T  # noqa: E402
from build_deck import (AMBER, ASSETS, BLUE, BODY, GREEN, HEAD, MONO, NUM, ORANGE, RED, SYM,  # noqa: E402
                        Inches, MSO_ANCHOR, MSO_SHAPE, PP_ALIGN, Pt, rgb)
from build_deck_t2 import GREY, LBLUE, PF, PIX, ring  # noqa: E402

ROOT = B.ROOT
OUT = ROOT / "ppt" / "video"
NUMS = ROOT / "ppt" / "task2_numbers.json"
TH = B.LIGHT
TERM = "050B14"
CHAPTERS = ["Hook", "Problem", "Idea", "Proof", "Results", "Product", "Close"]
STAGE = ["Seed", "Draw the plant as data", "Render as a diagram", "Prove three ways", "Ask models, explain failures"]


class VDeck(B.Deck):
    CHAPTERS = CHAPTERS
    FOOTER = "PipingFlow  \u00B7  Line of Sight  \u00B7  Innodata AI Hackathon, Track 2"

    def __init__(self, args):
        super().__init__({}, args)
        self.scenes = []
        self._beat = 0

    # ---- scene + beat bookkeeping
    def scene(self, sid, chapter):
        s = self.prs.slides.add_slide(self.blank)
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = rgb(TH["bg"])
        self.cur = {"id": sid, "chapter": chapter, "beats": []}
        self.scenes.append(self.cur)
        self.s = s
        # static chrome: chapter strip, brand, gradient stripe
        x, w, gap = 0.7, 11.93, 0.08
        cw = (w - gap * (len(self.CHAPTERS) - 1)) / len(self.CHAPTERS)
        for i, name in enumerate(self.CHAPTERS):
            on = i == chapter
            col = ORANGE if on else (TH["accent"] if i < chapter else TH["bar_off"])
            self.text(s, x + i * (cw + gap), 0.22, cw, 0.25, ("\u25CF " if on else "") + name, size=11,
                      color=ORANGE if on else TH["mut"], font=HEAD if on else BODY)
            self.box(s, x + i * (cw + gap), 0.5, cw, 0.05, fill=col)
        self.gradient_stripe(s, 7.42, 0.08)
        self.text(s, 0.7, 7.1, 7, 0.25, self.FOOTER, size=10, color=TH["mut"])
        return s

    @contextmanager
    def beat(self, n, say):
        before = len(self.s.shapes)
        yield
        k = 0
        for shp in list(self.s.shapes)[before:]:
            if not shp.name.startswith(f"b{n}_"):
                shp.name = f"b{n}_{k}_{shp.name.split()[0]}"
            k += 1
        if say:
            self.cur["beats"].append({"n": n, "say": say})

    # ---- kinetic bits
    def title(self, text, sub=None):
        self.box(self.s, 0.7, 0.98, 0.09, 0.62, fill=ORANGE)
        self.text(self.s, 0.95, 0.9, 11.7, 0.78, text, size=34, color=TH["ink"], font=HEAD, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        if sub:
            self.text(self.s, 0.95, 1.68, 11.7, 0.4, sub, size=16, color=TH["mut"])

    def card(self, x, y, w, h, accent=None, fill=None):
        self.box(self.s, x, y, w, h, fill=fill or TH["card"], radius=0.12)
        if accent:
            self.box(self.s, x, y, 0.09, h, fill=accent)

    def pillv(self, x, y, w, text, fill, fg="FFFFFF", h=0.42, size=14):
        self.box(self.s, x, y, w, h, fill=fill, radius=h / 2)
        self.text(self.s, x, y, w, h, text, size=size, color=fg, font=HEAD, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

    def picture(self, name, x, y, w, border=True):
        if border:
            self.box(self.s, x - 0.05, y - 0.05, w + 0.1, w * 0.75 + 0.1, fill=None, line=TH["line"], lw=1.25)
        p = Path(name) if Path(name).is_absolute() else PIX / name
        return self.s.shapes.add_picture(str(p), Inches(x), Inches(y), width=Inches(w))


def pc(v):
    return "n/a" if v is None else f"{v}"


def build(args):
    N = json.loads(NUMS.read_text(encoding="utf-8"))
    ds, va, gr, cl = N["dataset"], N["validity"], N["groups"], N["model"]
    total = ds["base"] + ds["twin"] + ds["nuisance"]
    c0, c1, c3 = cl["c0_all"], cl["c1"], cl["c3"]
    gap = cl["gap"]
    d = VDeck(args)
    s = None

    def V(v, dflt=0):
        return dflt if v is None else v

    # ================================================================== 1 HOOK
    s = d.scene("hook", 0)
    iw = 7.3
    sc = iw / 1600
    with d.beat(1, f"Can the chemical from feed S one reach tank T two? On a piping diagram, the answer hides in three tiny symbols."):
        d.picture("tg_2157_cross_contamination_t2_A.png", 0.7, 1.5, iw)
        d.card(8.45, 1.55, 4.2, 1.7, accent=ORANGE)
        d.text(s, 8.75, 1.65, 3.8, 0.3, "THE QUESTION", size=12, color=ORANGE, font=HEAD, bold=True)
        d.text(s, 8.75, 2.0, 3.75, 1.2, "Can chemical feed from S-1 reach tank T-2?", size=22, color=TH["ink"], font=HEAD, spacing=1.0)
    rows = [(2, "Open or closed?", "Open or closed?", (1305, 690), 3.5),
            (3, "Joined or just crossing?", "Joined, or just crossing?", (920, 565), 4.35),
            (4, "Which way does it flow?", "Which way does the check valve flow?", (1250, 377), 5.2)]
    for n, head, say, (px, py), y in rows:
        with d.beat(n, say):
            ring(d, s, px, py, 0.7, 1.5, sc, n - 1, col=ORANGE, d=0.62)
            d.card(8.45, y, 4.2, 0.72, accent=RED)
            d.text(s, 8.75, y, 3.8, 0.72, head, size=19, color=TH["ink"], font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
    with d.beat(5, f"We asked an AI model {total} questions like this. Looking at the picture, it got {pc(c1)} percent right."):
        d.text(s, 8.45, 6.05, 1.9, 0.9, f"{pc(c1)}%", size=48, color=ORANGE, font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        d.text(s, 10.35, 6.05, 2.4, 0.9, f"of {total} questions answered right, with the picture", size=14, color=TH["mut"], anchor=MSO_ANCHOR.MIDDLE, spacing=1.0)

    # ================================================================== 2 TITLE
    s = d.scene("title", 0)
    with d.beat(1, "Hi judges, I am Kiranpreet Kaur, team Line of Sight. This is PipingFlow, our Track 2 entry."):
        s.shapes.add_picture(str(B.LOGO), Inches(0.9), Inches(1.5), height=Inches(0.8))
        d.text(s, 0.9, 2.65, 11.5, 1.2, "PipingFlow", size=80, color=TH["ink"], font=HEAD, bold=True)
        d.text(s, 0.95, 4.0, 11.4, 1.0, "A visual task factory whose every answer is proven from the pixels.", size=28, color=TH["accent"], font=HEAD, spacing=1.0)
        d.box(s, 0.95, 5.25, 1.6, 0.06, fill=ORANGE)
        d.text(s, 0.95, 5.5, 11, 0.4, [[("Team  ", {"color": ORANGE, "font": HEAD, "bold": True}), ("Line of Sight", {}),
                                        ("      Team leader and member  ", {"color": ORANGE, "font": HEAD, "bold": True}), ("Kiranpreet Kaur", {})]],
               size=18, color=TH["ink"])
        d.text(s, 0.95, 6.0, 11, 0.4, "Innodata AI Hackathon  \u00B7  Track 2  \u00B7  Visual Task Factory", size=15, color=TH["mut"])

    # ================================================================== 3 PROBLEM
    s = d.scene("problem", 1)
    with d.beat(1, "Engineers use these diagrams to decide what is safe to open or service. A hollow valve is open, a filled one is closed."):
        d.title("Small symbols, big consequences", "A P&ID is the standard drawing of a plant's pipes, valves and tanks.")
    sym = [(1, "Open or closed?", "A hollow valve is open, a filled one is closed. Misread it and a line you think is isolated is still live.", None),
           (2, "Joined or just crossing?", "A solid dot joins two pipes. With no dot they only cross. Misread it and you trace fluid to the wrong tank.",
            "Pipes join only at a solid dot. Without one, they just cross."),
           (3, "Which way does it flow?", "A check valve passes fluid one way only. Misread it and you miss a backflow path.",
            "A check valve passes fluid one way only. Misread any of these, and you trace the wrong path.")]
    for i, (n, head, body, say) in enumerate(sym):
        with d.beat(n, say):
            x = 0.7 + i * 4.1
            d.card(x, 2.4, 3.85, 2.75, accent=RED)
            d.pillv(x + 0.3, 2.65, 0.5, str(n), ORANGE, h=0.5, size=16)
            d.text(s, x + 0.95, 2.65, 2.8, 0.5, head, size=21, color=TH["ink"], font=HEAD, anchor=MSO_ANCHOR.MIDDLE, spacing=0.95)
            d.text(s, x + 0.3, 3.4, 3.4, 1.7, body, size=16, color=TH["mut"], spacing=1.02)
    with d.beat(4, "So a fair test needs the picture, enough evidence, a proven answer, and real variety."):
        d.text(s, 0.7, 5.5, 8, 0.3, "A GOOD VISUAL TEST NEEDS FOUR THINGS", size=12, color=ORANGE, font=HEAD, bold=True)
        for i, t in enumerate(["Needs the picture", "Enough evidence", "A proven answer", "Real variety"]):
            x = 0.7 + i * 3.05
            d.box(s, x, 5.95, 2.9, 0.75, fill=TH["card"], line=TH["accent"], lw=1.25, radius=0.37)
            d.text(s, x, 5.95, 2.9, 0.75, t, size=17, color=TH["ink"], font=HEAD, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

    # ================================================================== 4 IDEA
    s = d.scene("idea", 2)
    with d.beat(1, "Here is the idea: a seeded factory."):
        d.title("A seeded factory delivers verified questions", "One seed and a few difficulty settings go in. Pictures, questions and proofs come out.")
    labs = [(1, "A seed", "plus difficulty settings", BLUE, None),
            (2, "Draw the plant", "as plain data first", BLUE, "It draws a plant as plain data first: tanks, pipes, valves and their states."),
            (3, "Render a diagram", "a P&ID picture", BLUE, "Then it renders a P and ID picture."),
            (4, "Prove each answer", "three independent ways", GREEN, "Every answer is proven three independent ways, before any model sees it."),
            (5, "Ask the models", "score, then explain", ORANGE, "Only then do we ask models, score them strictly, and explain failures.")]
    bw, gp = 2.2, 0.28
    for i, (n, head, sub, col, say) in enumerate(labs):
        with d.beat(n, say):
            x = 0.7 + i * (bw + gp)
            d.card(x, 2.5, bw, 2.2)
            d.box(s, x, 2.5, bw, 0.09, fill=col)
            d.text(s, x + 0.2, 2.75, 0.7, 0.6, str(n), size=32, color=col, font=NUM, bold=True)
            d.text(s, x + 0.2, 3.45, bw - 0.35, 0.5, head, size=19, color=TH["ink"], font=HEAD, spacing=0.95)
            d.text(s, x + 0.2, 4.15, bw - 0.35, 0.5, sub, size=14, color=TH["mut"], spacing=1.0)
            if i < 4:
                d.arrow(s, [(x + bw + 0.02, 3.6), (x + bw + gp - 0.02, 3.6)], color=TH["accent"], w=2.5)
    with d.beat(6, "You get a frozen question set, a report, and a training pack."):
        for i, (t, col) in enumerate([("tasks, pictures, manifest", BLUE), ("findings report", GREEN), ("training pack", ORANGE)]):
            d.box(s, 0.7 + i * 4.1, 5.2, 3.9, 0.8, fill=col, radius=0.12)
            d.text(s, 0.7 + i * 4.1, 5.2, 3.9, 0.8, t, size=19, color="FFFFFF", font=HEAD, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        d.text(s, 0.7, 6.25, 12, 0.4, "A pixel witness is a checker that reads only the picture, never the data behind it.", size=14, color=TH["mut"])

    # ================================================================== 5 TRIPLE VERIFICATION
    s = d.scene("routes", 3)
    with d.beat(1, "First, the generator knows the answer, because it drew the plant as a graph."):
        d.title("Three independent routes must agree", "A task is kept only when all three give the same answer.")
    routes = [("1", "Generator truth", "Input: the plant data it drew.", "Knows the answer by construction.", BLUE),
              ("2", "Independent solver", "Input: the same plant data.", "A second algorithm, so a bug in the first cannot hide.", BLUE),
              ("3", "Pixel-only witness", "Input: the PNG and nothing else.", "Finds pipes, valves, dots and arrows, rebuilds the graph and solves again.", ORANGE)]
    rsay = {1: None, 2: "Second, an independent solver recomputes it with a different algorithm.",
            3: "Third, a pixel witness. It never sees the data. It reads only the picture, rebuilds the graph, and solves again."}
    for i, (num, head, inp, body, col) in enumerate(routes):
        n = i + 1
        with d.beat(n, rsay[n]):
            x = 0.7 + i * 4.1
            d.card(x, 2.5, 3.85, 3.0)
            d.box(s, x, 2.5, 3.85, 0.09, fill=col)
            d.text(s, x + 0.25, 2.7, 0.6, 0.6, num, size=32, color=col, font=NUM, bold=True)
            d.text(s, x + 0.95, 2.78, 2.8, 0.5, head, size=21, color=TH["ink"], font=HEAD)
            d.text(s, x + 0.25, 3.5, 3.4, 0.4, inp, size=14, color=ORANGE, font=HEAD, bold=True)
            d.text(s, x + 0.25, 4.0, 3.4, 1.4, body, size=16, color=TH["mut"], spacing=1.02)
            if i < 2:
                d.text(s, x + 3.85, 3.6, 0.25, 0.7, "=", size=30, color=TH["mut"], font=NUM, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    with d.beat(4, f"A task is kept only if all three agree. All {va['all_checks']} of {total} pass."):
        d.box(s, 0.7, 5.8, 11.93, 0.9, fill=GREEN, radius=0.12)
        d.text(s, 0.7, 5.8, 11.93, 0.9, f"Keep the task only if all three answers match  \u00B7  {va['all_checks']} of {total} pass", size=23, color="FFFFFF", font=HEAD,
               bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

    # ================================================================== 6 TWINS
    s = d.scene("twins", 3)
    iw = 5.75
    sc = iw / 1600
    with d.beat(1, "A twin pair. Same question: can S one reach T two? In drawing A, valve V zero one is open, so yes."):
        d.title("Twin drawings: one valve flips the answer", "Real pictures from the factory. Only valve V-01 differs. The question text is identical.")
        d.picture("tg_2157_cross_contamination_t2_A.png", 0.7, 2.25, iw)
        ring(d, s, 315, 440, 0.7, 2.25, sc, None, col=GREEN, d=0.55)
        d.text(s, 0.7, 6.65, 3.6, 0.4, "Drawing A: V-01 open", size=17, color=TH["ink"], font=HEAD)
        d.pillv(4.6, 6.58, 1.85, "answer: YES", GREEN, size=15)
    with d.beat(2, "In drawing B we close that one valve, and the answer is no."):
        d.picture("tg_2157_cross_contamination_t2_B.png", 6.9, 2.25, iw)
        ring(d, s, 315, 440, 6.9, 2.25, sc, None, col=RED, d=0.55)
        d.text(s, 6.9, 6.65, 3.6, 0.4, "Drawing B: V-01 closed", size=17, color=TH["ink"], font=HEAD)
        d.pillv(10.8, 6.58, 1.85, "answer: NO", RED, size=15)
    with d.beat(3, "A model that ignores the picture must answer the same twice, so it cannot get the pair right. That is how we catch guessing."):
        d.box(s, 6.0, 4.35, 1.3, 0.8, fill=TH["bg"], line=ORANGE, lw=2, radius=0.4)
        d.text(s, 6.0, 4.35, 1.3, 0.8, "pair", size=18, color=ORANGE, font=HEAD, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

    # ================================================================== 7 SELF-TEST
    s = d.scene("selftest", 3)
    with d.beat(1, f"We also attack our own checker: flip a valve, erase a dot, cut a pipe. The witness caught all {va['selftest_caught']} of {va['selftest_total']}."):
        d.title("We attack our own checker", "Every deliberate corruption must be caught by the pixel witness.")
        d.text(s, 0.95, 2.45, 5.6, 1.4, f"{va['selftest_caught']} / {va['selftest_total']}", size=84, color=GREEN, font=NUM, bold=True)
        d.text(s, 0.95, 3.95, 5.6, 0.5, "deliberate corruptions caught", size=20, color=TH["ink"], font=HEAD)
        mut = ["flip a valve", "erase a dot", "fake a dot", "reverse a check valve", "cut a pipe", "swap two labels", "change a flow number"]
        for i, t in enumerate(mut):
            x, y = 0.95 + (i % 3) * 2.1, 4.75 + (i // 3) * 0.62
            d.box(s, x, y, 1.95, 0.5, fill=TH["card"], line=TH["line"], radius=0.25)
            d.text(s, x, y, 1.95, 0.5, t, size=12, color=TH["ink"], align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    with d.beat(2, f"{va['rebuild_checked']} tasks rebuilt from seeds came out byte for byte identical, and {va['pytest_passed']} tests pass."):
        for i, (big, lab, col) in enumerate([(f"{va['rebuild_identical']} / {va['rebuild_checked']}", "pictures identical after a fresh rebuild", TH["accent"]),
                                             (f"{va['pytest_passed']}", "automated tests passing", GREEN),
                                             (f"{va['all_checks']} / {total}", "tasks passed all eight checks", TH["accent"])]):
            y = 2.45 + i * 1.5
            d.card(7.4, y, 5.25, 1.3, accent=col)
            d.text(s, 7.7, y, 2.6, 1.3, big, size=40, color=col, font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
            d.text(s, 10.3, y, 2.3, 1.3, lab, size=14, color=TH["mut"], anchor=MSO_ANCHOR.MIDDLE, spacing=1.0)

    # ================================================================== 8 RESULTS
    s = d.scene("results", 4)
    hdr = (f"Picture: {pc(c1)}%.  Same diagram as text: {pc(c3)}%" if c3 is not None and gap is not None and gap >= 10
           else "How the model scores on the final set")
    with d.beat(1, f"Now the results. We tested {cl['name']} on all {total} tasks. With no picture at all, it scores {pc(c0)} percent."):
        d.title(hdr, f"{cl['name']}  \u00B7  accuracy by condition  \u00B7  a guess at the most common answer scores about {N['prior']}%")
        ybase, hmax = 6.45, 3.5
        for pct in (0, 50, 100):
            yy = ybase - hmax * pct / 100
            d.box(s, 0.95, yy, 7.6, 0.012, fill=TH["line"])
            d.text(s, 0.2, yy - 0.13, 0.7, 0.26, f"{pct}%", size=10, color=TH["mut"], align=PP_ALIGN.RIGHT)
        yp = ybase - hmax * N["prior"] / 100
        d.box(s, 0.95, yp, 7.6, 0.02, fill=RED)
    bars = [(1, "C0 blind", c0, cl["n_c0"], GREY), (2, "C1 picture", c1, cl["n_c1"], BLUE), (3, "C3 state as text", c3, cl["n_c3"], GREEN)]
    bsay = {1: None,
            2: f"Given the picture, it reaches {pc(c1)} percent.",
            3: (f"Handed the diagram as text, it reaches {pc(c3)} percent. So much of the failure is in reading the picture."
                if c3 is not None and gap is not None and gap >= 10 else
                f"Handed the diagram as text, it reaches {pc(c3)} percent.")}
    for n, lab, v, nn, col in bars:
        if n == 3 and c3 is None:
            continue
        with d.beat(n, bsay[n]):
            bx = 1.3 + (n - 1) * 2.55
            bh = 3.5 * V(v) / 100
            d.box(s, bx, ybase - bh, 1.9, max(0.05, bh), fill=col, radius=0.04)
            d.text(s, bx, ybase - bh - 0.55, 1.9, 0.5, f"{pc(v)}%", size=28, color=TH["ink"], font=NUM, bold=True, align=PP_ALIGN.CENTER)
            d.text(s, bx - 0.2, ybase + 0.08, 2.3, 0.3, lab, size=14, color=TH["ink"], font=HEAD, align=PP_ALIGN.CENTER)
            d.text(s, bx - 0.2, ybase + 0.4, 2.3, 0.25, f"{nn} tasks", size=11, color=TH["mut"], align=PP_ALIGN.CENTER)
    pair_say = (f"On twin pairs, it got both drawings right {pc(cl['pair'])} percent of the time, and gave the same answer to both in {pc(cl['collapse'])} percent."
                if cl["pair"] is not None else "The twin pair figures are still being computed.")
    with d.beat(4, pair_say):
        cs = [(f"{pc(cl['pair'])}%", "twin pairs answered correctly", GREEN), (f"{pc(cl['collapse'])}%", "got the same answer twice", RED),
              (f"{pc(cl['flip'])}%", "answers flipped by a style-only change", AMBER)]
        for i, (big, lab, col) in enumerate(cs):
            y = 2.6 + i * 1.45
            d.card(9.05, y, 3.6, 1.3, accent=col)
            d.text(s, 9.35, y + 0.08, 3.2, 0.6, big, size=32, color=col, font=NUM, bold=True)
            d.text(s, 9.35, y + 0.75, 3.2, 0.5, lab, size=13, color=TH["mut"], spacing=1.0)

    # ================================================================== 9 SKILLS
    s = d.scene("skills", 4)
    sk = {k: v for k, v in N["skills"].items() if v["c1"] is not None}
    best = max(sk, key=lambda k: sk[k]["c1"]) if sk else None
    worst = min(sk, key=lambda k: sk[k]["c1"]) if sk else None
    pretty = lambda k: k.replace("_", " ")
    t_c1 = N["tiers"]["c1"]
    sk_say = (f"With the picture, {pretty(best)} reaches {sk[best]['c1']} percent, but {pretty(worst)} only {sk[worst]['c1']}."
              if sk else "Accuracy varies by skill.")
    with d.beat(1, sk_say):
        d.title("Where the model succeeds and where it breaks", f"{cl['name']}, accuracy with the picture, by skill and by difficulty tier")
        d.text(s, 0.95, 2.35, 5, 0.3, "BY SKILL", size=12, color=ORANGE, font=HEAD, bold=True)
        y = 2.8
        for k, v in N["skills"].items():
            d.text(s, 0.95, y, 3.1, 0.55, pretty(k), size=15, color=TH["ink"], font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
            d.box(s, 4.1, y + 0.1, 4.0, 0.36, fill=TH["card"], radius=0.06)
            w = max(0.06, 4.0 * V(v["c1"]) / 100)
            col = GREEN if v["c1"] is not None and v["c1"] >= 70 else (BLUE if v["c1"] is not None and v["c1"] >= 40 else RED)
            d.box(s, 4.1, y + 0.1, w, 0.36, fill=col, radius=0.06)
            d.text(s, 8.2, y, 0.9, 0.55, f"{pc(v['c1'])}%", size=16, color=TH["ink"], font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
            y += 0.82
    tier_say = (f"Across difficulty tiers, accuracy goes from {t_c1[0]} percent on tier one to {t_c1[2]} percent on tier three."
                if all(t is not None for t in t_c1) else "Accuracy also varies across the three difficulty tiers.")
    with d.beat(2, tier_say):
        d.text(s, 9.5, 2.35, 3.2, 0.3, "BY TIER", size=12, color=ORANGE, font=HEAD, bold=True)
        for t in range(3):
            x0 = 9.55 + t * 1.05
            v = t_c1[t]
            bh = 2.9 * V(v) / 100
            d.box(s, x0, 5.9 - bh, 0.85, max(0.05, bh), fill=BLUE, radius=0.04)
            d.text(s, x0 - 0.1, 5.9 - bh - 0.4, 1.05, 0.35, f"{pc(v)}%", size=16, color=TH["ink"], font=NUM, bold=True, align=PP_ALIGN.CENTER)
            d.text(s, x0 - 0.1, 5.98, 1.05, 0.3, f"Tier {t + 1}", size=13, color=TH["ink"], font=HEAD, align=PP_ALIGN.CENTER)
    with d.beat(3, None):
        d.box(s, 0.95, 6.55, 11.7, 0.5, fill=TH["card"], radius=0.1)
        d.text(s, 1.15, 6.55, 11.3, 0.5, "Small cells: read the pattern, not single points.  Every number is recomputed from the stored responses.", size=14,
               color=TH["mut"], anchor=MSO_ANCHOR.MIDDLE)

    # ================================================================== 10 PRODUCT
    s = d.scene("product", 5)
    with d.beat(1, "A handful of commands: generate, verify, self-test, ask the models, report."):
        d.title("One command per stage, plus a training pack")
        d.box(s, 0.95, 2.1, 6.3, 4.4, fill=TERM, radius=0.12)
        for i, c in enumerate(["FF5F57", "FEBC2E", "28C840"]):
            d.box(s, 1.2 + i * 0.28, 2.3, 0.17, 0.17, fill=c, shape=MSO_SHAPE.OVAL)
        cmds = [("factory.cli generate", "build tasks from a seed"), ("factory.cli verify", "check hashes, manifest"),
                ("validate.selftest", "corrupt pictures, expect catches"), ("eval.api_eval", "ask the model: C0, C1, C3"),
                ("eval.report", "write the findings report"), ("validate.audit", "recompute every number")]
        d.text(s, 1.2, 2.75, 5.9, 0.35, "$ python -m <module> [command]", size=14, color="7FC4FF", font=MONO)
        for i, (c, t) in enumerate(cmds):
            d.text(s, 1.2, 3.25 + i * 0.5, 5.9, 0.4, [[(f"{c:<21}", {"color": "FFB066"}), (t, {"color": "E8EEF5"})]], size=13, font=MONO)
    with d.beat(2, f"Every task is also a training environment: {N['product']['envs']} with a standalone reward, and {N['product']['sft']} worked solutions."):
        for i, (f, h, col) in enumerate([("envs.jsonl", f"{N['product']['envs']} environments", BLUE), ("verifier.py", "standalone reward", BLUE),
                                         ("sft.jsonl", f"{N['product']['sft']} worked solutions", ORANGE)]):
            y = 2.1 + i * 1.5
            d.card(7.6, y, 5.05, 1.3, accent=col)
            d.text(s, 7.9, y + 0.15, 4.6, 0.4, f, size=16, color=col, font=MONO, bold=True)
            d.text(s, 7.9, y + 0.65, 4.6, 0.5, h, size=20, color=TH["ink"], font=HEAD)
    with d.beat(3, "The reward never pays out for the decoy answer, so a model cannot learn the shortcut."):
        for i, (lab, val, col) in enumerate([("right answer", "1.0", GREEN), ("near miss", "0.5", AMBER), ("planted decoy", "0.0", RED)]):
            x = 0.95 + i * 2.15
            d.box(s, x, 6.65, 2.0, 0.55, fill=TH["card"], radius=0.1)
            d.box(s, x, 6.65, 0.08, 0.55, fill=col)
            d.text(s, x + 0.2, 6.65, 1.2, 0.55, lab, size=12, color=TH["ink"], anchor=MSO_ANCHOR.MIDDLE)
            d.text(s, x + 1.35, 6.65, 0.6, 0.55, val, size=17, color=col, font=NUM, bold=True, align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)

    # ================================================================== 11 STACK AND COST
    s = d.scene("stack", 5)
    with d.beat(1, "A plain, tested stack: Python, matplotlib, NumPy and NetworkX, on a laptop CPU."):
        d.title("A plain stack that runs on a laptop", "Everything is open and listed in the submission.")
        for i, t in enumerate(["Python 3.12", "matplotlib", "NumPy and SciPy", "NetworkX", "Pillow", "pytest", "Docker rebuild check", "SHA-256 manifest"]):
            x, y = 0.95 + (i % 4) * 3.0, 2.5 + (i // 4) * 0.95
            d.box(s, x, y, 2.8, 0.7, fill=TH["card"], line=TH["line"], radius=0.35)
            d.text(s, x, y, 2.8, 0.7, t, size=16, color=TH["ink"], font=HEAD, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    with d.beat(2, "Model calls used a free-tier key, and replies are cached, so model spend was zero dollars."):
        for i, (big, lab, col) in enumerate([(f"{total}", "tasks generated", TH["accent"]), (f"{N['cost']['calls_final']}", "model calls", TH["accent"]),
                                             ("$0", "model spend, free tier", GREEN)]):
            x = 0.95 + i * 4.0
            d.card(x, 4.75, 3.7, 1.9, accent=col)
            d.text(s, x + 0.3, 4.85, 3.2, 0.95, big, size=52, color=col, font=NUM, bold=True)
            d.text(s, x + 0.3, 5.9, 3.2, 0.5, lab, size=16, color=TH["mut"])

    # ================================================================== 12 LIMITS
    s = d.scene("limits", 5)
    with d.beat(1, "Honestly, only one model is scored on the full set: a small, fast, free-tier model. So these findings describe that model, not every frontier model."):
        d.title("What we have not done yet", "Stated plainly, each paired with the next step.")
        for i, (h, t, nxt) in enumerate([("One model fully scored", "A small, fast model on a free tier. A second free model hit API limits.", "Add stronger and open models on the same frozen tasks."),
                                         ("Synthetic drawings only", "No real plant drawings were tested.", "Hand-check a small held-out set of real P&IDs."),
                                         ("No controlled ablations", "We did not vary crossing style or resolution on a fixed plant.", "Redraw the same plants with plain crossings.")]):
            y = 2.4 + i * 1.45
            d.card(0.95, y, 6.0, 1.25, accent=RED)
            d.text(s, 1.25, y + 0.1, 5.5, 0.4, h, size=19, color=TH["ink"], font=HEAD)
            d.text(s, 1.25, y + 0.55, 5.5, 0.65, t, size=14, color=TH["mut"], spacing=1.0)
            d.text(s, 7.15, y, 0.5, 1.25, "\u2192", size=28, color=TH["accent"], font=SYM, anchor=MSO_ANCHOR.MIDDLE)
            d.card(7.75, y, 4.9, 1.25, accent=GREEN)
            d.text(s, 8.05, y, 4.5, 1.25, nxt, size=15, color=TH["ink"], anchor=MSO_ANCHOR.MIDDLE, spacing=1.0)

    # ================================================================== 13 CLOSE
    s = d.scene("close", 6)
    iw = 6.2
    sc = iw / 1600
    with d.beat(1, "Back to the valve. A model cannot be trusted to read a plant diagram until we can prove, from the pixels, what the right answer is."):
        d.picture("tg_2157_cross_contamination_t2_B.png", 0.7, 1.7, iw)
        ring(d, s, 315, 440, 0.7, 1.7, sc, None, col=ORANGE, d=0.6)
    with d.beat(2, "That is what PipingFlow does: every answer proven from the pixels. Thank you, judges."):
        d.text(s, 7.35, 1.9, 5.4, 1.9, ["Seen by the model.", "Proven from the pixels."], size=36, color=TH["ink"], font=HEAD, bold=True, spacing=1.05)
        d.box(s, 7.35, 4.0, 1.6, 0.06, fill=ORANGE)
        d.text(s, 7.35, 4.3, 5.4, 1.4, [[("PipingFlow", {"font": HEAD, "bold": True, "size": 26, "color": TH["accent"]})],
                                        [("Team Line of Sight  \u00B7  Kiranpreet Kaur", {"size": 17})],
                                        [("Innodata AI Hackathon, Track 2", {"size": 15, "color": TH["mut"]})]], color=TH["ink"], spacing=1.25)
        d.text(s, 7.35, 6.0, 5.4, 0.7, "Thank you.", size=32, color=ORANGE, font=HEAD, bold=True)

    OUT.mkdir(parents=True, exist_ok=True)
    pptx = OUT / "PipingFlow_Video.pptx"
    d.prs.save(pptx)
    script = [{"id": sc_["id"], "chapter": sc_["chapter"], "beats": sorted(sc_["beats"], key=lambda b: b["n"])} for sc_ in d.scenes]
    (OUT / "script.json").write_text(json.dumps(script, indent=2), encoding="utf-8")
    words = sum(len(b["say"].split()) for sc_ in script for b in sc_["beats"])
    print("saved", pptx, "scenes:", len(script), "narration words:", words, f"(~{words / 150:.1f} min)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", default="Line of Sight")
    ap.add_argument("--leader", default="Kiranpreet Kaur")
    build(ap.parse_args())


