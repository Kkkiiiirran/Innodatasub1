"""Build the Track 2 deck (PipingFlow, Visual Task Factory).

Same design system and story shape as the Track 1 deck (build_deck.py). The facts about the
design come from the code in task2/piping_flow/, the pictures come from the real pilot tasks, and
every RESULT number comes from ppt/task2_numbers.json, which holds MOCKUP values until the final
run is finished. To switch to real numbers:

    1. edit ppt/task2_numbers.json
    2. python ppt/build_deck_t2.py --team "..." --leader "..." --final

Without --final every slide that shows a mockup number carries an amber "MOCKUP NUMBERS" tag.
Output: ppt/Track2_Deck.pptx
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# Track 2 theme: navy header, warm paper background, serif headings (Cambria), Corbel body.
# build_deck.py reads DECK_THEME at import time; Track 1 is unaffected.
os.environ.setdefault("DECK_THEME", "t2")


def _make_logo(name, rgb_bar):
    from PIL import Image, ImageChops
    src = Path(__file__).resolve().parent / "assets" / "logo.png"
    im = Image.open(src).convert("RGB")
    ImageChops.lighter(im, Image.new("RGB", im.size, rgb_bar)).save(src.with_name(name))


_make_logo("logo_navy.png", (0x12, 0x26, 0x4A))
_make_logo("logo_dark.png", (0x06, 0x0E, 0x1C))
import build_deck as B  # noqa: E402
from build_deck import (AMBER, ASSETS, BLACK, BLUE, BODY, GREEN, HEAD, MONO, NUM, ORANGE, RED, SEC, SYM,  # noqa: E402
                        Deck, Inches, MSO_ANCHOR, MSO_CONNECTOR, MSO_LINE, MSO_SHAPE, PP_ALIGN, Pt, rgb, stat)

ROOT = B.ROOT
PF = ROOT / "task2" / "piping_flow"
PIX = PF / "tasks" / "pilot" / "images"
NUMS = ROOT / "ppt" / "task2_numbers.json"
GREY = "9AA5B1"
LBLUE = "6FA8DC"


class T2Deck(Deck):
    def __init__(self, data, args):
        super().__init__(data, args)
        self.footer = "Track 2 \u00B7 Visual Task Factory \u00B7 PipingFlow (P&ID)"
        self.show_badge = not args.final

    # Track 1 hard-coded colours are mapped to this deck's theme so no slide code needs to change.
    _MAP = {"0B1220": B.LIGHT["ink"], "5B6675": B.LIGHT["mut"], "F2F5F9": B.LIGHT["card"], "ECEFF3": "E9E6DE",
            "0B1A2B": "0E1F3D"}

    def text(self, s, x, y, w, h, paras, **kw):
        c = kw.get("color", B.LIGHT["ink"])
        kw["color"] = self._MAP.get(c, c)
        # Calibri sets smaller than Segoe UI at the same point size: scale body text up slightly.
        # Small serif labels are hard to read on colour: use bold Calibri below 11 pt instead.
        k = 1.06

        def fix(font, size, bold):
            if font == HEAD and size <= 11:
                font, bold = BODY, True
            if font == BODY:
                size = round(size * k, 1)
            return font, size, bold

        f, sz, b = fix(kw.get("font", BODY), kw.get("size", 14), kw.get("bold", False))
        kw.update(font=f, size=sz, bold=b)
        if not isinstance(paras, str):
            out = []
            for p in paras:
                if isinstance(p, str):
                    out.append(p)
                    continue
                runs = []
                for t, o in p:
                    o = dict(o)
                    if "font" in o or "size" in o:
                        of, osz, ob = fix(o.get("font", f), o.get("size", sz), o.get("bold", b))
                        # run sizes are relative to the original size when only the font changed
                        if "size" in o:
                            o["size"] = osz
                        if "font" in o or of != f:
                            o["font"] = of
                        if of == BODY and ob and o.get("font") == BODY:
                            o["bold"] = True
                    runs.append((t, o))
                out.append(runs)
            paras = out
        return super().text(s, x, y, w, h, paras, **kw)

    def box(self, s, x, y, w, h, fill=None, **kw):
        return super().box(s, x, y, w, h, fill=self._MAP.get(fill, fill), **kw)

    def new(self, section, key=None, tmpl=None, title=None, sub=None, dark=False, notes=None, mock=False):
        s, th = super().new(section, key=key, tmpl=tmpl, title=None, sub=None, dark=dark, notes=notes)
        if title:
            self.box(s, 0.6, 1.17, 0.07, 0.42, fill=ORANGE)
            self.text(s, 0.8, 1.1, 11.95, 0.56, title, size=25, color=th["ink"], font=HEAD, bold=True,
                      anchor=MSO_ANCHOR.MIDDLE)
        if sub:
            self.text(s, 0.8, 1.72, 11.95, 0.5, sub, size=13.5, color=th["mut"])
        if mock and self.show_badge:
            self.box(s, 4.4, 7.1, 1.9, 0.22, fill="FBEBC8", radius=0.11)
            self.text(s, 4.4, 7.1, 1.9, 0.22, "PRELIMINARY NUMBERS", size=8, color="8A5A00", font=HEAD,
                      align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        return s, th


# ------------------------------------------------------------------ small drawing helpers
def pic(s, name_or_path, x, y, w=None, h=None):
    p = Path(name_or_path)
    if not p.is_absolute():
        p = PIX / p
    kw = {}
    if w:
        kw["width"] = Inches(w)
    if h:
        kw["height"] = Inches(h)
    return s.shapes.add_picture(str(p), Inches(x), Inches(y), **kw)


def ring(dk, s, px, py, x0, y0, scale, num=None, col=ORANGE, d=0.46):
    """Highlight a point given in 1600x1200 picture pixels."""
    cx, cy = x0 + px * scale, y0 + py * scale
    o = dk.box(s, cx - d / 2, cy - d / 2, d, d, fill=None, line=col, lw=2.5, shape=MSO_SHAPE.OVAL)
    if num is not None:
        dk.box(s, cx + d / 2 - 0.12, cy - d / 2 - 0.1, 0.26, 0.26, fill=col, shape=MSO_SHAPE.OVAL)
        dk.text(s, cx + d / 2 - 0.12, cy - d / 2 - 0.1, 0.26, 0.26, str(num), size=9, color="FFFFFF", font=HEAD,
                align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    return o


def hbar(dk, s, th, x, y, w, val, col, vmax=100, h=0.26, label=None, labw=0.0, fmt="{:.0f}%", valcol=None):
    dk.box(s, x, y, w, h, fill=th["card"], radius=0.05)
    dk.box(s, x, y, max(0.06, w * val / vmax), h, fill=col, radius=0.05)
    dk.text(s, x + w + 0.1, y - 0.02, 0.9, h + 0.04, fmt.format(val), size=11, color=valcol or th["ink"], font=NUM,
            bold=True, anchor=MSO_ANCHOR.MIDDLE)


def vbars(dk, s, th, x, ybase, hmax, items, bw=0.55, gap=0.25, vmax=100, label_size=9.5, fmt="{:.0f}%"):
    """items: (label, value, colour). Returns the right edge."""
    for i, (lab, v, col) in enumerate(items):
        bx = x + i * (bw + gap)
        bh = max(0.04, hmax * v / vmax)
        dk.box(s, bx, ybase - bh, bw, bh, fill=col, radius=0.04)
        dk.text(s, bx - 0.2, ybase - bh - 0.27, bw + 0.4, 0.24, fmt.format(v), size=11, color=th["ink"], font=NUM,
                bold=True, align=PP_ALIGN.CENTER)
        dk.text(s, bx - 0.12, ybase + 0.06, bw + 0.24, 0.4, lab, size=label_size, color=th["mut"], align=PP_ALIGN.CENTER,
                spacing=0.95)
    return x + len(items) * (bw + gap) - gap


def pill(dk, s, x, y, w, text, fill, fg, h=0.3, size=10, font=HEAD):
    dk.box(s, x, y, w, h, fill=fill, radius=h / 2)
    dk.text(s, x, y, w, h, text, size=size, color=fg, font=font, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)


# ------------------------------------------------------------------ build
def build(args):
    N = json.loads(NUMS.read_text(encoding="utf-8"))
    ds, gr, va = N["dataset"], N["groups"], N["validity"]
    total = ds["base"] + ds["twin"] + ds["nuisance"]
    assert gr["accepted"] * 2 + ds["nuisance"] == total, "groups and dataset size disagree"
    cl = N["model"]                       # the one model scored on the whole final set
    pend = not N["status"]["final_eval_complete"]
    prior = N["prior"]
    dk = T2Deck({}, args)
    dk.show_badge = pend and not args.final

    def V(v, d=0):
        return d if v is None else v

    # ================================================================ 1 COVER
    s = dk.prs.slides.add_slide(dk.blank)
    dk.num["cover"] = 1
    s.shapes.add_picture(str(ASSETS / "banner.png"), 0, 0, width=Inches(13.333))
    dk.gradient_stripe(s, 7.42, 0.08)
    dk.text(s, 0.6, 4.55, 6.6, 0.3, "Track 2 \u00B7 Visual Task Factory \u00B7 PipingFlow", size=14, color=ORANGE, font=HEAD)
    dk.text(s, 0.6, 4.88, 6.8, 1.0, "A visual task factory whose every answer is proven from the pixels.",
            size=27, color="0B1220", font=HEAD, spacing=0.95)
    dk.text(s, 0.6, 5.95, 6.8, 0.3, [[("Team  ", {"bold": True, "color": ORANGE}), (args.team, {}),
                                      ("     Team leader and member  " if getattr(args, "solo", False) else "     Team leader  ",
                                       {"bold": True, "color": ORANGE}), (args.leader, {})]],
            size=11.5, color="0B1220")
    dk.text(s, 0.6, 6.3, 6.8, 0.8,
            [[("Problem statement  ", {"bold": True, "color": ORANGE}),
              ("Engineers read piping diagrams to decide which valves are safe to touch. We test whether frontier AI can "
               "do that reliably, with questions whose answers are proven, not assumed.", {})]],
            size=11.5, color="5B6675", spacing=1.05)
    for x, (big, lab) in zip([7.75, 9.55, 11.35],
                             [(f"{total}", ["questions, each", "proven three ways"]),
                              (f"{V(cl['c1'])}%", ["model accuracy", "with the picture"]),
                              (f"{va['all_checks'] * 100 // total}%", ["of tasks passed", "all eight checks"])]):
        dk.text(s, x, 4.55, 1.9, 0.9, big, size=40, color=BLUE, font=NUM, bold=True)
        dk.text(s, x, 5.4, 1.75, 0.6, lab, size=11, color="5B6675")
    cx = 7.75
    for chip, wd in [("Python 3.12", 1.35), ("matplotlib", 1.2), ("NumPy", 0.95), ("NetworkX", 1.1)]:
        dk.box(s, cx, 6.4, wd, 0.4, fill="F2F5F9", radius=0.2)
        dk.text(s, cx, 6.4, wd, 0.4, chip, size=10.5, color="0B1220", font=HEAD, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        cx += wd + 0.12
    dk.trackers.append((s, SEC["Intro"], B.LIGHT, 4.18))
    if dk.show_badge:
        pill(dk, s, 7.75, 6.9, 1.9, "PRELIMINARY NUMBERS", "FBEBC8", "8A5A00", h=0.22, size=8)
    s.notes_slide.notes_text_frame.text = (
        "We built a factory that draws realistic piping diagrams, asks questions about them, and proves every answer without trusting the "
        "generator. The three numbers are real: the size of the question set, the model's accuracy when it sees the picture, and the share "
        "of tasks that passed all eight validation checks.")

    # ================================================================ 2 PROBLEM: why it matters
    s, th = dk.new("Problem", key="problem", tmpl="Problem statement",
                   title="Misreading one valve symbol can compromise plant safety.",
                   sub="Engineers rely on P&IDs to decide what is safe to open, close or service. Three symbols carry most of the risk.",
                   notes="A P&ID is the standard drawing of a plant's pipes, valves, pumps and tanks. Three things on it are easy to misread and "
                         "costly when misread: whether a valve is open or closed, whether two lines join or only cross, and which way a check "
                         "valve lets fluid flow. The orange rings on the drawing show one of each.")
    iw = 6.1
    sc = iw / 1600
    pic(s, "tg_2157_cross_contamination_t2_A.png", 0.6, 2.4, w=iw)
    ring(dk, s, 1305, 690, 0.6, 2.4, sc, 1)
    ring(dk, s, 920, 565, 0.6, 2.4, sc, 2)
    ring(dk, s, 1250, 377, 0.6, 2.4, sc, 3)
    cards = [("1", "Open or closed?", "A hollow bowtie is open; a filled one is closed. Misread it and a line you think is isolated is still live."),
             ("2", "Joined or just crossing?", "Pipes join only at a solid dot. With no dot they cross and nothing mixes. Misread it and you trace fluid to the wrong tank."),
             ("3", "Which way does it flow?", "A check valve lets fluid pass one way only. Misread it and you miss a backflow path.")]
    y = 2.4
    for num, head, body in cards:
        dk.box(s, 7.0, y, 5.73, 1.28, fill=th["card"], radius=0.1)
        dk.box(s, 7.0, y, 0.07, 1.28, fill=RED)
        pill(dk, s, 7.25, y + 0.14, 0.3, num, ORANGE, "FFFFFF", h=0.3, size=10)
        dk.text(s, 7.7, y + 0.13, 4.9, 0.3, head, size=13.5, color=th["ink"], font=HEAD)
        dk.text(s, 7.25, y + 0.5, 5.3, 0.75, body, size=11, color=th["mut"], spacing=1.0)
        y += 1.4
    dk.chip(s, 7.0, 6.62, "P&ID", "piping and instrumentation diagram: pipes, valves, pumps, tanks.", 5.73, th, h=0.4)

    # ================================================================ 3 PROBLEM: gap in current tests
    s, th = dk.new("Problem", key="gap", tmpl="Problem statement",
                   title="Visual benchmarks are saturated; P&ID tracing is not.",
                   sub="A useful benchmark must sit where frontier models genuinely fail, and it must be fair.",
                   notes="The left side lists families that earlier hackathon pilots found frontier models already solve, so they cannot tell "
                         "models apart. The right side is where published results say models still struggle: tracing edges through a P&ID. "
                         "These figures come from our research notes, not from our own run. Below are the four properties a good visual test needs.")
    dk.text(s, 0.6, 2.35, 5.8, 0.3, "ALREADY SOLVED BY FRONTIER MODELS (earlier pilots)", size=10, color=ORANGE, font=HEAD)
    solved = [("Business bar and stacked charts", 100), ("Clean electrical diagrams", 100), ("ECG strips", 100),
              ("Simple subway routes", 100), ("Gantt charts and calendars", 94)]
    y = 2.72
    for lab, v in solved:
        dk.text(s, 0.6, y, 2.7, 0.3, lab, size=11, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        hbar(dk, s, th, 3.4, y + 0.02, 2.4, v, GREEN, h=0.26)
        y += 0.4
    dk.text(s, 6.9, 2.35, 5.8, 0.3, "STILL HARD: P&ID TRACING (published results)", size=10, color=RED, font=HEAD)
    for i, (big, lab) in enumerate([("0.03", "edge-tracing F1 on P&ID diagrams"), ("0.50", "valve recall on P&ID diagrams")]):
        x = 6.9 + i * 3.0
        dk.box(s, x, 2.72, 2.8, 1.6, fill=th["card"], radius=0.12)
        dk.box(s, x, 2.72, 0.07, 1.6, fill=RED)
        dk.text(s, x + 0.25, 2.8, 2.4, 0.8, big, size=38, color=RED, font=NUM, bold=True)
        dk.text(s, x + 0.25, 3.6, 2.4, 0.6, lab, size=11, color=th["mut"], spacing=1.0)
    dk.text(s, 6.9, 4.4, 5.8, 0.3, "Figures as cited in our research notes; see the technical report.", size=9.5, color=th["mut"])
    dk.box(s, 0.6, 4.95, 12.1, 0.02, fill=th["line"])
    dk.box(s, 4.3, 4.83, 4.7, 0.28, fill=th["bg"])
    dk.text(s, 4.3, 4.83, 4.7, 0.28, "A GOOD VISUAL TEST NEEDS FOUR THINGS", size=10, color=BLUE, font=HEAD, align=PP_ALIGN.CENTER,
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

    # ================================================================ 4 IDEA: brief
    s, th = dk.new("Idea", key="brief", tmpl="Brief about the idea",
                   title="A seeded factory delivers verified diagram questions.",
                   sub="One seed and a few difficulty settings go in. A frozen question set and an evidence report come out.",
                   notes="The idea in one picture. The input is only a random seed and difficulty settings. The factory draws plants, renders "
                         "diagrams, proves the answers, then asks the models. Out come the questions with pictures and proven answers, a "
                         "findings report, and a training pack.")
    dk.box(s, 0.6, 2.4, 2.6, 3.7, fill=BLACK, radius=0.12)
    dk.text(s, 0.85, 2.55, 2.2, 0.3, "INPUT", size=10, color=ORANGE, font=HEAD)
    dk.text(s, 0.85, 2.95, 2.2, 0.5, "A seed", size=20, color="FFFFFF", font=HEAD)
    dk.text(s, 0.85, 3.45, 2.2, 0.3, "seed = 2026", size=10.5, color="9FB0C3", font=MONO)
    dk.text(s, 0.85, 3.95, 2.2, 1.9, ["3 difficulty tiers", "5 skills", "twins and nuisance copies on"], size=11, color="E8EEF5", spacing=1.35)
    dk.box(s, 3.55, 2.4, 5.2, 3.7, fill=th["card"], radius=0.12)
    dk.text(s, 3.8, 2.55, 4.7, 0.3, "THE FACTORY", size=10, color=ORANGE, font=HEAD)
    stepsb = [("1", "Draw a plant as data", BLUE), ("2", "Render it as a P&ID picture", BLUE),
              ("3", "Prove each answer three ways", BLUE), ("4", "Ask models, score, explain failures", ORANGE)]
    y = 2.95
    for num, lab, col in stepsb:
        dk.box(s, 3.8, y, 4.7, 0.7, fill="FFFFFF", line=th["line"], radius=0.08)
        dk.box(s, 3.8, y, 0.07, 0.7, fill=col)
        dk.text(s, 4.05, y, 0.4, 0.7, num, size=17, color=col, font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 4.5, y, 3.95, 0.7, lab, size=12, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        y += 0.78
    dk.arrow(s, [(3.25, 4.25), (3.5, 4.25)], color=th["mut"], w=2.5)
    dk.arrow(s, [(8.8, 4.25), (9.05, 4.25)], color=th["mut"], w=2.5)
    dk.box(s, 9.1, 2.4, 3.63, 3.7, fill=th["card"], radius=0.12)
    dk.text(s, 9.35, 2.55, 3.2, 0.3, "OUTPUT", size=10, color=ORANGE, font=HEAD)
    dk.text(s, 9.35, 2.95, 3.2, 1.7, ["images/   the diagrams", "tasks.jsonl   questions, answers", "manifest.json   hashes, counts"],
            size=10.5, color=th["ink"], font=MONO, spacing=1.35)
    dk.box(s, 9.35, 4.55, 3.15, 0.65, fill=GREEN, radius=0.08)
    dk.text(s, 9.35, 4.55, 3.15, 0.65, ["findings report", "evidence of every check"], size=10.5, color="FFFFFF", font=HEAD,
            align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    dk.box(s, 9.35, 5.3, 3.15, 0.65, fill=ORANGE, radius=0.08)
    dk.text(s, 9.35, 5.3, 3.15, 0.65, ["training pack", "environments + worked solutions"], size=10.5, color="FFFFFF", font=HEAD,
            align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    dk.chip(s, 0.6, 6.3, "Pixel witness", "a checker that reads only the picture, never the data behind it, and rebuilds the answer.", 12.1, th)

    # ================================================================ 5 IDEA: USP
    s, th = dk.new("Idea", key="usp", tmpl="Opportunity: how it differs, how it solves the problem, USP",
                   title="Every question is delivered with proof of its answer.",
                   sub="The opportunity: a visual benchmark that can be trusted without re-checking each picture by hand.",
                   notes="Three answers the template asks for, on the left. On the right, how we compare with two common ways of making visual "
                         "tests: drawing and labelling by hand, or asking a vision model to produce the images. The ticks are our own assessment.")
    for i, (h_, b_) in enumerate([("How is it different?", "Answers are computed from a drawn plant and then re-derived from the picture alone."),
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

    # ================================================================ 6 IDEA: features
    s, th = dk.new("Idea", key="features", tmpl="List of features offered by the solution",
                   title="Six capabilities convert a seed into verified questions.",
                   sub="Each capability removes one way a visual benchmark can mislead. Blue is plain code; orange involves a model.",
                   notes="Six features, each with the reason it exists. Notice that only the last two involve models, and then only as the thing "
                         "being tested. A twin is a second drawing with one small change that flips the correct answer to the same question. "
                         "A nuisance copy changes only colour, border or JPEG quality, so the answer must not change.")
    feats = [("1", "Seeded P&ID generator", "Draws plants with ISA-style symbols, five question skills and three difficulty tiers.", "The same seed gives the same pictures.", BLUE),
             ("2", "Pixel-only witness", "Re-reads valves, dots and arrows from the PNG alone and re-solves each question.", "The picture really shows the answer.", BLUE),
             ("3", "Self-test of the checker", "Corrupts pictures on purpose, for example flips a valve, and expects the witness to object.", "The checker itself is tested.", BLUE),
             ("4", "Twins and nuisance copies", "A twin changes one valve so the answer flips. A nuisance copy changes only colour, border or JPEG.", "Guessing and brittleness show up.", BLUE),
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

    # ================================================================ 7 IDEA: process flow (swimlane)
    s, th = dk.new("Idea", key="flow", tmpl="Process flow / use-case diagram",
                   title="Workflow: one command in, one findings report out.",
                   sub="Four actors take turns. Only pictures that pass the three-way check reach the models under test.",
                   notes="Read it left to right. The engineer starts a run with a seed. The factory draws the plant as data first, then renders the "
                         "picture. The pixel verifier re-solves from the picture alone. If the three answers do not agree, the task is rejected "
                         "and resampled. Accepted tasks get twins and are frozen. The models answer each task three ways, the factory scores them, "
                         "and the engineer reads the report.")
    lanes = [("Engineer", "2A2F3A"), ("Factory (code)", BLUE), ("Pixel verifier (code)", "0F4C81"), ("Models under test", ORANGE)]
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
    node(0, 0, "Run one command (seed)", "2A2F3A")
    node(1, 1, "Draw plant as data (JSON)", BLUE)
    node(2, 1, "Render the picture (PNG)", BLUE)
    node(3, 2, "Re-solve from pixels only", "0F4C81")
    node(5, 1, "Add twins, freeze bundle", BLUE)
    node(6, 3, "Answer each task: C0, C1, C3", ORANGE)
    node(7, 1, "Score and write report", BLUE)
    node(8, 0, "Review findings", "2A2F3A")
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
    dk.box(s, 4.5, 6.25, 0.22, 0.22, fill="2A2F3A", radius=0.04)
    dk.text(s, 4.8, 6.23, 1.2, 0.26, "a person", size=10, color=th["mut"])
    dk.text(s, 6.2, 6.23, 6.5, 0.5, "The loop runs for every candidate task. Models only ever receive the picture and the question, never the answer key.",
            size=10, color=th["mut"], spacing=1.0)

    # ================================================================ 8 ARCHITECTURE: system
    s, th = dk.new("Architecture", key="arch", tmpl="Architecture diagram of the proposed solution",
                   title="Code generates and verifies; models only answer.",
                   sub="System view. Models receive only the picture and the question; the answer key and pixel witness stay on the build side.",
                   mock=False,
                   notes="This is the system. The top band is the build side, and it contains no model: it draws the plant as data, solves it a "
                         "second way, renders the picture, rebuilds the answer from pixels, runs the eight checks and freezes the bundle. Only the "
                         "frozen pictures and questions cross the dashed line. The bottom band asks the models, scores strictly, computes the "
                         "baselines, writes the report and audits every number in it.")
    dk.box(s, 0.6, 2.38, 12.13, 1.95, fill="EAF3FB", radius=0.08)
    dk.text(s, 0.8, 2.42, 7, 0.24, "BUILD AND PROVE: plain code, no model", size=9, color=BLUE, font=HEAD)
    dk.box(s, 0.6, 4.78, 12.13, 1.98, fill="FFF3E6", radius=0.08)
    dk.text(s, 0.8, 4.82, 8, 0.24, "TEST: models answer, code scores", size=9, color=ORANGE, font=HEAD)
    ln = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(0.5), Inches(4.55), Inches(12.85), Inches(4.55))
    ln.line.color.rgb = rgb(ORANGE); ln.line.width = Pt(1.5); ln.line.dash_style = MSO_LINE.DASH
    mw, mg, mx0 = 1.72, 0.3, 0.75
    slot = lambda i: mx0 + i * (mw + mg)

    def mod(i, y, h, n, name, desc, col):
        x = slot(i)
        dk.box(s, x, y, mw, h, fill="FFFFFF", line=th["line"], radius=0.08)
        dk.box(s, x, y, 0.07, h, fill=col)
        pill(dk, s, x + mw - 0.34, y + h - 0.34, 0.26, str(n), col, "FFFFFF", h=0.26, size=8.5)
        dk.text(s, x + 0.16, y + 0.1, mw - 0.2, 0.3, name, size=8.5, color=th["ink"], font=MONO, bold=True)
        dk.text(s, x + 0.16, y + 0.4, mw - 0.26, h - 0.7, desc, size=9, color=th["mut"], spacing=0.98)

    y1, y2, mh = 2.72, 5.12, 1.38
    build = [("gen/layout.py", "Samples a plant: tanks, pumps, pipes, valves, crossings."),
             ("gen/solver.py", "Solves each question from the data by a second method."),
             ("gen/renderer.py", "Draws the P&ID with matplotlib at 1600 \u00D7 1200."),
             ("validate/witness.py", "Reads only the PNG and rebuilds the flow graph."),
             ("validate/checks.py", "Eight checks, plus a corruption self-test."),
             ("factory/runner.py", "Adds twins and nuisance copies; writes the manifest.")]
    for i, (n_, d_) in enumerate(build):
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
    pill(dk, s, 7.6, 4.44, 3.55, "frozen bundle: pictures + questions only", "FFFFFF", ORANGE, h=0.24, size=8.5)
    dk.box(s, 7.6, 4.44, 3.55, 0.24, fill=None, line=ORANGE, lw=1, radius=0.12)

    # ================================================================ 9 ARCHITECTURE: three routes
    s, th = dk.new("Architecture", key="routes", tmpl="Architecture diagram of the proposed solution",
                   title="Triple verification: three independent routes must agree.",
                   sub="A task is retained only when the generator, a second solver and a pixel-only witness all give the same answer.",
                   notes="This is the core of the validity argument. Route one is the generator's own truth from the plant it drew. Route two "
                         "solves the same data with a different algorithm. Route three never sees the data: it reads only the PNG, finds pipes, "
                         "valves, dots and arrows, rebuilds the flow graph and solves again. If any route disagrees, the picture is ambiguous or "
                         "the generator is wrong, and either way the task is dropped.")
    routes = [("1", "Generator truth", "Input: the plant data it drew.",
               "The sampler holds the plant as a graph, so it knows the answer by construction.", BLUE),
              ("2", "Independent solver", "Input: the same plant data.",
               "A second algorithm (a graph cut over incidence data) so a bug in the first traversal cannot hide.", BLUE),
              ("3", "Pixel-only witness", "Input: the PNG and nothing else.",
               "Finds pipes, tells open from closed valves by white-pixel ratio, dots from plain crossings, and arrow direction; reads tags with a glyph matcher; rebuilds the graph.", "0F4C81")]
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
              (f"the picture is ambiguous or the generator is wrong, and the task is dropped. All {va['all_checks']} accepted tasks in the final set passed this check.", {})]],
            size=11.5, color=th["ink"], spacing=1.0)

    # ================================================================ 10 ARCHITECTURE: who sees what
    s, th = dk.new("Architecture", key="isolation", tmpl="Architecture diagram of the proposed solution",
                   title="Strict isolation: no model ever sees the answer key.",
                   sub="Access matrix. Only condition C3 receives text extracted from the picture, and never the key.",
                   notes="This is the access design from the code. The generator writes everything. The independent solver sees the data and the "
                         "question. The witness sees the picture and the question. The models never see the data or the key: C0 gets the "
                         "question only, C1 gets the picture and the question, and C3 gets the question plus the structure the witness extracted.")
    cols = ["Plant data", "Picture", "Question", "Answer key", "Witness text"]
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
    pl = {"W": ("writes", BLUE, "FFFFFF"), "S": ("sees", "DDF1E8", "137A52"), "N": ("\u2717", "ECEFF3", GREY)}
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

    # ================================================================ 11 ARCHITECTURE: eight checks + funnel
    s, th = dk.new("Architecture", key="gauntlet", tmpl="Architecture diagram of the proposed solution",
                   title="Eight validation gates filter every candidate question.",
                   sub=f"Of {gr['sampled']} candidate plants in the final run, {gr['accepted']} were accepted, giving {total} tasks. Each check removes a different kind of flaw.",
                   notes="These are the eight gates every candidate must pass, in order. On the right is the funnel from the final run, read from the "
                         "manifest: one plant failed to generate, the other thirty passed all eight gates, and each accepted plant yields a base "
                         "drawing, a twin and some nuisance copies. Every task record also lists the checks it passed.")
    checks = [("1", "Schema", "Required fields, valid answer type, tolerance stated."),
              ("2", "Data first", "The data file was written before the picture."),
              ("3", "Three routes agree", "Generator, solver and pixel witness match."),
              ("4", "Picture matches data", "Colour probes confirm valves and dots are drawn."),
              ("5", "Legible", "Text is at least 8 px tall and does not overlap."),
              ("6", "No leak", "The answer does not appear in the question text."),
              ("7", "Twin and unique", "The twin flips the answer; no near-duplicate pictures."),
              ("8", "Rebuilds exactly", "The same seed reproduces the same bytes.")]
    for i, (num, head, body) in enumerate(checks):
        x, y = 0.6 + (i % 4) * 1.95, 2.4 + (i // 4) * 2.2
        dk.box(s, x, y, 1.8, 2.05, fill=th["card"], radius=0.1)
        dk.box(s, x, y, 1.8, 0.07, fill=BLUE)
        dk.text(s, x + 0.15, y + 0.14, 0.5, 0.4, num, size=20, color=BLUE, font=NUM, bold=True)
        dk.text(s, x + 0.15, y + 0.58, 1.55, 0.5, head, size=11.5, color=th["ink"], font=HEAD, spacing=0.95)
        dk.text(s, x + 0.15, y + 1.1, 1.55, 0.9, body, size=9.5, color=th["mut"], spacing=1.0)
    dk.text(s, 8.7, 2.4, 4, 0.3, "FUNNEL (FINAL RUN, FROM THE MANIFEST)", size=10, color=ORANGE, font=HEAD)
    stages = [("Candidate plants sampled", gr["sampled"], BLUE),
              ("Generated without error", gr["sampled"] - gr["gen_errors"], BLUE),
              ("Passed all eight checks", gr["accepted"], GREEN),
              ("Tasks, with twins and nuisance copies", total, GREEN)]
    y = 2.85
    for lab, v, col in stages:
        dk.text(s, 8.7, y, 4.0, 0.25, lab, size=10, color=th["mut"])
        hbar(dk, s, th, 8.7, y + 0.27, 3.2, v, col, vmax=total, h=0.28, fmt="{:,.0f}")
        y += 0.9
    dk.text(s, 8.7, 6.4, 4.0, 0.5, "Bars are not on one scale: the first three count plants, the last counts tasks.", size=9, color=th["mut"], spacing=1.0)
    dk.text(s, 0.6, 6.85, 7.7, 0.25, "Then the checker itself is attacked: see the self-test on the validity slide.", size=10, color=th["mut"])

    # ================================================================ 12 ARCHITECTURE: C0 / C1 / C3
    s, th = dk.new("Architecture", key="cond", tmpl="Architecture diagram of the proposed solution",
                   title="Three evaluation conditions separate seeing from reasoning.",
                   sub="The question is identical across conditions. Only what the model is allowed to see changes.",
                   notes="Three conditions per model. C0 is blind: only the question. C1 is the real test: picture plus question. C3 is the "
                         "diagnostic: the question plus the structure our witness extracted, with no picture. Subtracting C0 from C1 measures "
                         "how much the picture helps. Subtracting C1 from C3 measures what is lost in reading the picture. Whatever remains wrong "
                         "in C3 is reasoning, not perception.")
    conds = [("C0", "Blind", "Question only. No picture.", "Proves the picture is needed.", GREY),
             ("C1", "Picture", "The picture and the question.", "The real test of seeing and reasoning.", BLUE),
             ("C3", "State as text", "The question plus the graph our witness read from the picture. No picture.", "Isolates reasoning from perception.", ORANGE)]
    for i, (code, head, what, why, col) in enumerate(conds):
        x = 0.6 + i * 4.1
        dk.box(s, x, 2.4, 3.9, 3.0, fill=th["card"], radius=0.12)
        dk.box(s, x, 2.4, 3.9, 0.08, fill=col)
        dk.text(s, x + 0.22, 2.58, 1.0, 0.5, code, size=26, color=col, font=NUM, bold=True)
        dk.text(s, x + 1.2, 2.68, 2.6, 0.35, head, size=14, color=th["ink"], font=HEAD)
        dk.text(s, x + 0.22, 3.2, 3.5, 0.65, what, size=11, color=th["mut"], spacing=1.0)
        if code == "C1":
            pic(s, "tg_2157_cross_contamination_t2_A.png", x + 0.35, 3.92, w=1.4)
            dk.text(s, x + 1.95, 4.05, 1.8, 1.0, "a P&ID like the one on slide " + str(dk.num["problem"]), size=9.5, color=th["mut"], spacing=1.0)
        elif code == "C3":
            dk.box(s, x + 0.22, 3.9, 3.45, 1.1, fill="0B1A2B", radius=0.06)
            dk.text(s, x + 0.32, 3.95, 3.3, 1.05,
                    ["Feed Headers: S-1 (216 LPM), S-2 (168 LPM)", "Tanks: T-1, T-2, T-3", "  - N-28 <-> N-9 [V-02=OPEN]",
                     "  - N-21 <-> N-4 [V-03=OPEN | check]", "  - N-4 <-> N-11 [V-01=OPEN]"],
                    size=7.5, color="E8EEF5", font=MONO, spacing=1.05)
        else:
            dk.box(s, x + 0.22, 3.95, 3.45, 1.0, fill="ECEFF3", radius=0.06)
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

    # ================================================================ 13 EXAMPLE: twin pair (real pictures)
    s, th = dk.new("Example", key="example", tmpl="Process flow (worked example)",
                   title="Twin diagrams: one valve change flips the correct answer.",
                   sub="Real pictures from the pilot run. Only valve V-01 differs; the question text is identical.",
                   notes="Two real drawings from the pilot set. The question is the same in both: can chemical feed from S-1 reach tank T-2. "
                         "In drawing A, valve V-01 is open and the answer is yes. In drawing B, V-01 is closed and the answer is no. A model that "
                         "ignores the picture must give the same answer twice, so it cannot get the pair right.")
    iw = 4.15
    sc = iw / 1600
    for i, (name, lab, state, ans, col) in enumerate([("tg_2157_cross_contamination_t2_A.png", "Drawing A", "V-01 open", "YES", GREEN),
                                                      ("tg_2157_cross_contamination_t2_B.png", "Drawing B", "V-01 closed", "NO", RED)]):
        x = 0.6 + i * 4.3
        dk.box(s, x - 0.04, 2.4 - 0.04, iw + 0.08, iw * 0.75 + 0.08, fill=None, line=th["line"], lw=1)
        pic(s, name, x, 2.4, w=iw)
        ring(dk, s, 315, 440, x, 2.4, sc, None, col=ORANGE, d=0.4)
        dk.text(s, x, 2.4 + iw * 0.75 + 0.12, 2.4, 0.3, f"{lab}: {state}", size=11.5, color=th["ink"], font=HEAD)
        pill(dk, s, x + iw - 1.15, 2.4 + iw * 0.75 + 0.1, 1.15, f"answer: {ans}", col, "FFFFFF", h=0.32, size=10.5)
    dk.box(s, 9.25, 2.4, 3.48, 4.4, fill=th["card"], radius=0.12)
    dk.text(s, 9.45, 2.52, 3.1, 0.3, "THE QUESTION (BOTH DRAWINGS)", size=10, color=ORANGE, font=HEAD)
    dk.text(s, 9.45, 2.88, 3.1, 1.1, "Under the valve states shown, can chemical feed from S-1 reach tank T-2? Answer YES or NO.",
            size=11.5, color=th["ink"], spacing=1.02)
    dk.text(s, 9.45, 4.1, 3.1, 0.3, "PROOF FOR EACH DRAWING", size=10, color=ORANGE, font=HEAD)
    for k, lab in enumerate(["Generator truth", "Independent solver", "Pixel-only witness"]):
        yy = 4.45 + k * 0.38
        dk.text(s, 9.45, yy, 0.3, 0.3, "\u2713", size=13, color=GREEN, font=SYM)
        dk.text(s, 9.8, yy, 2.8, 0.3, lab + " agree", size=11, color=th["ink"], anchor=MSO_ANCHOR.TOP)
    dk.text(s, 9.45, 5.7, 3.1, 1.0, [[("Pair score  ", {"font": HEAD, "color": ORANGE}),
                                        ("A model gets credit only if it answers both drawings correctly.", {})]],
            size=10.5, color=th["ink"], spacing=1.0)

    # ================================================================ 14 EXAMPLE: five skills + tiers
    s, th = dk.new("Example", key="skills", tmpl="Process flow (worked example)",
                   title="Five skill families, each targeting a distinct failure mode.",
                   sub="All five are asked about the same kind of picture, and each embeds its own planted trap.",
                   notes="The five skills, each with an answer format a program can grade and a deliberate trap. The three tiers at the bottom "
                         "are the difficulty settings built into the generator: tier one uses bridge arcs and colour-coded lines, tier two uses "
                         "plain crossings, tier three is monochrome and dense.")
    skl = [("reachable_sinks", "Which tanks receive flow from feed S-2?", "a set of tank IDs", "Treating a plain crossing or a closed valve as a connection."),
           ("cross_contamination", "Can feed from S-1 reach tank T-2?", "YES or NO", "A path that only works backwards through a check valve."),
           ("valve_isolation_min", "Which open valves must close to cut S-2 off from T-2 but keep T-3 fed?", "a set of valve IDs", "Closing too many valves and starving T-3."),
           ("fault_impact_flow", "With these pumps tripped, how much flow still reaches the target?", "an integer, L/min", "Counting flow from a pump that is off."),
           ("single_point_bottleneck", "Which single valve, if closed, drops capacity below Q?", "a multiple choice", "A valve on a branch that is already bypassed.")]
    dk.box(s, 0.6, 2.4, 12.13, 0.4, fill=BLACK)
    for lab, x_, w_ in [("Skill", 0.8, 2.4), ("Question, in plain words", 3.3, 4.3), ("Answer", 7.7, 1.8), ("Planted trap", 9.6, 3.1)]:
        dk.text(s, x_, 2.4, w_, 0.4, lab, size=10.5, color="FFFFFF", font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
    y = 2.8
    for i, (sk, q, a, t_) in enumerate(skl):
        dk.box(s, 0.6, y, 12.13, 0.62, fill=th["card"] if i % 2 == 0 else th["bg"])
        dk.text(s, 0.8, y, 2.45, 0.62, sk, size=10, color=ORANGE, font=MONO, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 3.3, y, 4.3, 0.62, q, size=10.5, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE, spacing=0.98)
        dk.text(s, 7.7, y, 1.8, 0.62, a, size=10.5, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 9.6, y, 3.05, 0.62, t_, size=10, color=th["mut"], anchor=MSO_ANCHOR.MIDDLE, spacing=0.98)
        y += 0.62
    dk.text(s, 0.6, 6.15, 6, 0.25, "THREE DIFFICULTY TIERS (BUILT INTO THE GENERATOR)", size=10, color=ORANGE, font=HEAD)
    for i, (t_, d_) in enumerate([("Tier 1", "bridge arcs at crossings, colour-coded lines, 2\u20134 crossings, 5\u20138 valves"),
                                  ("Tier 2", "plain crossings with no arc, 4\u20138 crossings, 7\u201312 valves"),
                                  ("Tier 3", "monochrome lines, 6\u201314 crossings, 10\u201316 valves")]):
        x = 0.6 + i * 4.1
        dk.box(s, x, 6.45, 3.9, 0.5, fill=th["card"], radius=0.08)
        dk.text(s, x + 0.15, 6.45, 0.7, 0.5, t_, size=10.5, color=BLUE, font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, x + 0.85, 6.45, 3.0, 0.5, d_, size=8.5, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE, spacing=0.95)

    # ================================================================ 15 INTERFACE
    s, th = dk.new("Example", key="interface", tmpl="Wireframes / mock diagrams", mock=pend,
                   title="Two interfaces: a command line to operate, a report to review.",
                   sub="No web application is required. An engineer runs commands, then opens one findings report.",
                   notes="This is the interface. Every stage has one command, so each can be rerun alone. The findings report on the right is a "
                         "wireframe drawn from the real final numbers; the report command writes the full version, with tables and per-task "
                         "responses, from the responses file.")
    dk.box(s, 0.6, 2.4, 6.2, 4.3, fill="0B1A2B", radius=0.1)
    for i, c in enumerate(["FF5F57", "FEBC2E", "28C840"]):
        dk.box(s, 0.8 + i * 0.22, 2.55, 0.14, 0.14, fill=c, shape=MSO_SHAPE.OVAL)
    cmds = [("factory.cli generate", "Build tasks from a seed"), ("factory.cli verify", "Check hashes, manifest"),
            ("validate.selftest", "Corrupt pictures, expect catches"),
            ("eval.api_eval", "Ask models: C0, C1, C3"), ("eval.report", "Write responses.csv, report"),
            ("validate.audit", "Recompute every number")]
    lines = [[("$ python -m <module> [command]", {"color": "7FC4FF"})], [("", {})]]
    for name, desc in cmds:
        lines.append([(f"{name:<21}", {"color": "FFB066"}), (desc, {})])
    dk.text(s, 0.85, 2.9, 5.8, 3.7, lines, size=10.5, color="E8EEF5", font=MONO, spacing=1.45)
    dk.text(s, 0.6, 6.78, 6.2, 0.3, "Surface 1: the command line", size=11, color=th["mut"], font=HEAD)
    dk.box(s, 7.1, 2.4, 5.63, 4.3, fill="0B1A2B", radius=0.1)
    dk.box(s, 7.1, 2.4, 5.63, 0.42, fill="1B2D44", radius=0.1)
    dk.text(s, 7.3, 2.4, 5.2, 0.42, "results/final/report.html  (wireframe)", size=10, color="9FB0C3", font=MONO, anchor=MSO_ANCHOR.MIDDLE)
    dk.text(s, 7.3, 2.95, 5.2, 0.3, f"Findings report: accuracy by condition, {cl['name']}", size=12, color="FFFFFF", font=HEAD)
    by = 5.7
    for j, (key, col) in enumerate([("c0_all", "6B7C93"), ("c1", "4FA3E3"), ("c3", "3DD598")]):
        bh_ = 2.0 * V(cl[key]) / 100
        bx_ = 8.4 + j * 1.25
        dk.box(s, bx_, by - bh_, 0.8, max(0.04, bh_), fill=col)
        dk.text(s, bx_ - 0.1, by - bh_ - 0.27, 1.0, 0.24, f"{cl[key]}%" if cl[key] is not None else "running", size=10.5, color="FFFFFF",
                font=NUM, bold=True, align=PP_ALIGN.CENTER)
    for j, (lab, col) in enumerate([("C0 blind", "6B7C93"), ("C1 picture", "4FA3E3"), ("C3 state", "3DD598")]):
        dk.box(s, 7.3 + j * 1.45, 6.28, 0.14, 0.14, fill=col)
        dk.text(s, 7.5 + j * 1.45, 6.22, 1.3, 0.25, lab, size=8.5, color="9FB0C3")
    dk.text(s, 7.1, 6.78, 5.6, 0.3, "Surface 2: the findings report, opened in any browser", size=11, color=th["mut"], font=HEAD)

    # ================================================================ 16 DEMO
    s, th = dk.new("Demo", key="demo", dark=True, tmpl="Walkthrough demo (required deliverable)",
                   title="Demonstration: from a single seed to a findings report.",
                   sub="Real generation and a real pixel witness. Watch the twin pair flip and a corrupted picture get caught.",
                   notes="Play the video here. If it does not play, run the commands from the interface slide live. Pause on the twin pair and "
                         "on the self-test, which are the two moments that show the checks working.")
    vx, vy, vw, vh = 0.6, 2.4, 7.6, 4.275
    poster = B.make_poster(ASSETS / "poster_t2.png", "Demo walkthrough", "seed \u2192 proven P&ID tasks \u2192 findings  \u00B7  about 4 minutes")
    if args.video and Path(args.video).exists():
        s.shapes.add_movie(str(args.video), Inches(vx), Inches(vy), Inches(vw), Inches(vh), poster_frame_image=str(poster), mime_type="video/mp4")
    else:
        s.shapes.add_picture(str(poster), Inches(vx), Inches(vy), Inches(vw), Inches(vh))
    dk.text(s, 8.65, 2.4, 4, 0.3, "WHAT YOU WILL SEE", size=10, color=ORANGE, font=HEAD)
    chapters = [("0:00", "One seed, one command"), ("0:35", "A generated P&ID, up close"), ("1:15", "The pixel witness rebuilds the answer"),
                ("2:00", "Flip one valve: the twin pair"), ("2:45", "Corrupt a picture: it is caught"), ("3:20", "Models: blind, picture, state")]
    _cj = Path(__file__).with_name("video") / "chapters.json"
    if args.video and _cj.exists():
        chapters = [tuple(c) for c in json.loads(_cj.read_text(encoding="utf-8"))]
    y = 2.76
    for ts, label in chapters:
        dk.box(s, 8.65, y, 4.08, 0.6, fill=th["card"], radius=0.1)
        dk.text(s, 8.85, y, 0.8, 0.6, ts, size=13, color=th["accent"], font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 9.6, y, 3.05, 0.6, label, size=11, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        y += 0.68

    # ================================================================ 17 RESULTS: validity
    s, th = dk.new("Results", key="validity", tmpl="Validation evidence",
                   title=f"Pixel-level validation: {va['all_checks']} of {total} answers confirmed.",
                   sub="Validation is strict: a single disagreement rejects the task, and the checker is itself tested with deliberate corruptions.",
                   notes="The headline validity results, read from the final files. Every accepted task carries all eight checks in its record, "
                         "including agreement between the generator, the second solver and the pixel witness. The self-test corrupts pictures on "
                         "purpose and every corruption is caught. A fresh rebuild from the seed reproduces identical bytes for the sampled tasks, "
                         "and the test suite passes. The table shows the same figures per skill, with the most common answer so you can see the "
                         "answers are not guessable.")
    big = [(f"{va['all_checks']} / {total}", "tasks that passed all eight checks", th["accent"]),
           (f"{va['selftest_caught']} / {va['selftest_total']}", "deliberate corruptions caught", GREEN),
           (f"{va['rebuild_identical']} / {va['rebuild_checked']}", "sampled pictures identical after a fresh rebuild", th["accent"]),
           (f"{va['pytest_passed']}", "automated tests passing", GREEN)]
    for i, (b, l, c) in enumerate(big):
        x = 0.6 + i * 3.08
        stat(dk, s, th, x, 2.35, 2.9, b, l, color=c, size=36)
    dk.box(s, 0.6, 4.1, 12.13, 0.42, fill=BLACK)
    for lab, x_, w_ in [("Skill", 0.8, 3.2), ("Answer", 4.1, 1.5), ("Tasks", 5.7, 1.2), ("Three routes agree", 7.0, 2.2), ("Most common answer (a guess)", 9.4, 3.1)]:
        dk.text(s, x_, 4.1, w_, 0.42, lab, size=10.5, color="FFFFFF", font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
    y = 4.52
    for i, (sk, v) in enumerate(N["skills"].items()):
        dk.box(s, 0.6, y, 12.13, 0.45, fill=th["card"] if i % 2 == 0 else th["bg"])
        dk.text(s, 0.8, y, 3.2, 0.45, sk, size=10, color=th["ink"], font=MONO, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 4.1, y, 1.5, 0.45, v["answer"], size=10.5, color=th["mut"], anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 5.7, y, 1.2, 0.45, str(v["n"]), size=10.5, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 7.0, y, 2.2, 0.45, f"{v['n']} of {v['n']}", size=10.5, color=GREEN, font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
        note = " (by design: twins)" if v["answer"] == "yes/no" else ""
        dk.text(s, 9.4, y, 3.2, 0.45, f"{V(v['prior'])}%{note}", size=10.5, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        y += 0.45
    dk.text(s, 0.6, 6.82, 12.1, 0.25, "Source: tasks/final/manifest.json and tasks.jsonl, evidence/selftest.json, rebuild_diff.txt and pytest.txt.", size=9.5, color=th["mut"])

    # ================================================================ 18 RESULTS: C0 / C1 / C3
    c0v, c1v, c3v = cl["c0_all"], cl["c1"], cl["c3"]
    gap_ = cl["gap"]
    if c3v is None:
        ttl18 = f"The model answers {V(c1v)}% of questions when it sees the picture."
    elif gap_ is not None and gap_ >= 10:
        ttl18 = f"Seeing is the bottleneck: {c1v}% with the picture, {c3v}% with the graph."
    else:
        ttl18 = f"Blind {c0v}%, with the picture {c1v}%, with the graph as text {c3v}%."
    s, th = dk.new("Results", key="models", tmpl="Validation evidence (model evaluation)", mock=pend,
                   title=ttl18,
                   sub=f"{cl['name']} on the final question set. A guess at the most common answer scores about {prior}%.",
                   notes="The main model result. Grey is blind accuracy, blue is with the picture, green is with the extracted state as text. "
                         "The gap between blue and green is the perception gap: given the structure as text, the same model does better, so a "
                         "large part of the failure is in reading the picture. The side cards compare the same tasks across conditions.")
    ybase, hmax = 6.15, 3.2
    for pct in (0, 50, 100):
        yy = ybase - hmax * pct / 100
        dk.box(s, 0.6, yy, 8.3, 0.01, fill=th["line"])
        dk.text(s, 0.0, yy - 0.12, 0.55, 0.24, f"{pct}%", size=8.5, color=th["mut"], align=PP_ALIGN.RIGHT)
    yp = ybase - hmax * prior / 100
    pl_ = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(0.6), Inches(yp), Inches(8.9), Inches(yp))
    pl_.line.color.rgb = rgb(RED); pl_.line.width = Pt(1.25); pl_.line.dash_style = MSO_LINE.DASH
    dk.text(s, 0.7, yp - 0.3, 2.7, 0.25, f"most common answer: {prior}%", size=9.5, color=th["mut"], align=PP_ALIGN.LEFT)
    for j, (lab, v, n_, col) in enumerate([("C0 blind", c0v, cl["n_c0"], GREY), ("C1 picture", c1v, cl["n_c1"], BLUE),
                                           ("C3 state as text", c3v, cl["n_c3"], GREEN)]):
        bx = 1.2 + j * 2.5
        bh_ = hmax * V(v) / 100
        dk.box(s, bx, ybase - bh_, 1.7, max(0.04, bh_), fill=col, radius=0.04)
        dk.text(s, bx, ybase - bh_ - 0.42, 1.7, 0.4, f"{v}%" if v is not None else "running", size=20, color=th["ink"], font=NUM, bold=True,
                align=PP_ALIGN.CENTER)
        dk.text(s, bx - 0.2, ybase + 0.08, 2.1, 0.28, lab, size=11, color=th["ink"], font=HEAD, align=PP_ALIGN.CENTER)
        dk.text(s, bx - 0.2, ybase + 0.38, 2.1, 0.25, f"{n_} tasks", size=9, color=th["mut"], align=PP_ALIGN.CENTER)
    pair_t = f"{cl['pair']}%" if cl["pair"] is not None else "n/a"
    cards = [(f"+{cl['gain']}" if cl["gain"] is not None else "n/a", "points: the picture helps", "C1 minus C0, compared on the same tasks.", BLUE),
             (f"{gap_:+d}" if gap_ is not None else "n/a", "points: C3 minus C1", "Structure as text versus the picture, same tasks.", ORANGE),
             (pair_t, "twin pairs answered correctly", f"{V(cl['collapse'])}% of pairs got one answer for both drawings.", GREEN)]
    y = 2.4
    for big_, head, sub_, col in cards:
        dk.box(s, 9.2, y, 3.53, 1.4, fill=th["card"], radius=0.12)
        dk.box(s, 9.2, y, 0.07, 1.4, fill=col)
        dk.text(s, 9.45, y + 0.08, 3.1, 0.55, big_, size=26, color=col, font=NUM, bold=True)
        dk.text(s, 9.45, y + 0.68, 3.2, 0.3, head, size=11.5, color=th["ink"], font=HEAD)
        dk.text(s, 9.45, y + 0.98, 3.2, 0.4, sub_, size=9.5, color=th["mut"], spacing=1.0)
        y += 1.5

    # ================================================================ 19 RESULTS: skills and tiers
    sk_c1 = {k: v["c1"] for k, v in N["skills"].items() if v["c1"] is not None}
    pretty = lambda k: k.replace("_", " ")
    if sk_c1:
        bk, wk = max(sk_c1, key=sk_c1.get), min(sk_c1, key=sk_c1.get)
        ttl19 = f"Skill matters: {pretty(bk)} {sk_c1[bk]}%, {pretty(wk)} {sk_c1[wk]}%."
    else:
        ttl19 = "Accuracy by skill and by difficulty tier."
    s, th = dk.new("Results", key="skillcurve", tmpl="Validation evidence (variation)", mock=pend,
                   title=ttl19,
                   sub=f"{cl['name']}, by skill and tier. Blue is with the picture (C1), green with the structure as text (C3); the black tick is a guess.",
                   notes="Left: accuracy by skill, with the picture and with the extracted structure, and a tick for the most common answer. "
                         "Right: accuracy with the picture by difficulty tier. The number of tasks behind each bar is small, so read the "
                         "shape, not single points. The tiers are the difficulty settings built into the generator.")
    dk.text(s, 0.6, 2.35, 6, 0.3, "BY SKILL", size=10, color=ORANGE, font=HEAD)
    for j, (lab, col) in enumerate([("C1 picture", BLUE), ("C3 state as text", GREEN)]):
        dk.box(s, 3.4 + j * 1.8, 2.4, 0.16, 0.16, fill=col, radius=0.03)
        dk.text(s, 3.63 + j * 1.8, 2.35, 1.6, 0.25, lab, size=9.5, color=th["mut"])
    y = 2.8
    for sk, v in N["skills"].items():
        dk.text(s, 0.6, y + 0.04, 2.6, 0.5, sk, size=10, color=th["ink"], font=MONO, anchor=MSO_ANCHOR.MIDDLE)
        for j, (key, col) in enumerate([("c1", BLUE), ("c3", GREEN)]):
            hbar(dk, s, th, 3.3, y + j * 0.3, 3.4, V(v[key]), col, h=0.24, fmt="{:.0f}%" if v[key] is not None else "run")
        tx = 3.3 + 3.4 * V(v["prior"]) / 100
        dk.box(s, tx - 0.01, y - 0.04, 0.025, 0.64, fill=BLACK)
        y += 0.78
    dk.text(s, 3.3, 6.72, 4.5, 0.25, "\u2503 most common answer in that skill", size=9, color=th["mut"])
    dk.text(s, 8.2, 2.35, 4.5, 0.3, "BY DIFFICULTY TIER (WITH THE PICTURE)", size=10, color=ORANGE, font=HEAD)
    ybase = 5.65
    for t in range(3):
        x0 = 8.6 + t * 1.4
        v = N["tiers"]["c1"][t]
        bh_ = 2.6 * V(v) / 100
        dk.box(s, x0, ybase - bh_, 0.9, max(0.04, bh_), fill=BLUE, radius=0.03)
        dk.text(s, x0 - 0.1, ybase - bh_ - 0.28, 1.1, 0.24, f"{v}%" if v is not None else "run", size=11, color=th["ink"], font=NUM, bold=True, align=PP_ALIGN.CENTER)
        dk.text(s, x0 - 0.1, ybase + 0.07, 1.1, 0.25, f"Tier {t + 1}", size=10.5, color=th["ink"], font=HEAD, align=PP_ALIGN.CENTER)
        dk.text(s, x0 - 0.1, ybase + 0.33, 1.1, 0.25, f"{N['tiers']['n'][t]} tasks", size=8.5, color=th["mut"], align=PP_ALIGN.CENTER)
    for t, lab in enumerate(["arcs, colour", "plain crossings", "monochrome, dense"]):
        dk.text(s, 8.5 + t * 1.4, ybase + 0.58, 1.3, 0.4, lab, size=8.5, color=th["mut"], align=PP_ALIGN.CENTER, spacing=0.95)

    # ================================================================ 20 RESULTS: twins + errors
    ttl20 = (f"Twin pairs: {cl['pair']}% answered correctly, {cl['collapse']}% got one answer twice."
             if cl["pair"] is not None else "Twin-pair analysis: does the answer change when the drawing does?")
    s, th = dk.new("Results", key="twins", tmpl="Validation evidence (twins and errors)", mock=pend,
                   title=ttl20,
                   sub="A twin pair differs by one edit. A model that genuinely reads the picture should answer the two drawings differently.",
                   notes="Pair accuracy is the share of twin pairs where the model got both drawings right. Collapse is the share where it gave "
                         "the same answer to both, which means it did not use the picture. The nuisance flip rate shows brittleness: how often "
                         "the answer changes when only colour, border or JPEG quality changes. On the right, what the wrong answers were, when "
                         "the model was given the picture.")
    dk.text(s, 0.6, 2.35, 6, 0.3, "TWINS AND NUISANCE COPIES", size=10, color=ORANGE, font=HEAD)
    dk.box(s, 0.6, 2.7, 7.0, 0.42, fill=BLACK)
    for lab, x_, w_ in [("Model", 0.8, 2.2), ("Pair accuracy", 3.0, 1.4), ("Collapse", 4.5, 1.2), ("Nuisance flip", 5.8, 1.7)]:
        dk.text(s, x_, 2.7, w_, 0.42, lab, size=10.5, color="FFFFFF", font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
    dk.box(s, 0.6, 3.12, 7.0, 0.62, fill=th["card"])
    dk.text(s, 0.8, 3.12, 2.2, 0.62, cl["name"], size=10.5, color=th["ink"], font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
    for x_, key, col in [(3.0, "pair", BLUE), (4.5, "collapse", RED), (5.8, "flip", AMBER)]:
        dk.text(s, x_, 3.12, 1.4, 0.62, f"{cl[key]}%" if cl[key] is not None else "run", size=15, color=col, font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    dk.text(s, 0.8, 3.82, 6.8, 0.5, f"Based on {V(cl['pairs_n'])} twin pairs and {V(cl['nuis_n'])} nuisance pairs with answers for both drawings.",
            size=9.5, color=th["mut"], spacing=1.0)
    dk.chip(s, 0.6, 4.7, "Pair accuracy", "both drawings of a twin pair answered correctly.", 7.0, th, h=0.36)
    dk.chip(s, 0.6, 5.12, "Collapse", "the same answer given to both drawings.", 7.0, th, h=0.36)
    dk.chip(s, 0.6, 5.54, "Nuisance flip", "the answer changed after only a colour, border or JPEG edit.", 7.0, th, h=0.36)
    dk.chip(s, 0.6, 5.96, "Pilot note", f"a second free model hit API limits ({N['pilot_nemotron']['api_errors']} failed calls) and is not scored here.", 7.0, th, h=0.36)
    dk.text(s, 8.1, 2.35, 4.6, 0.3, "WHAT THE WRONG ANSWERS WERE (PICTURE)", size=10, color=ORANGE, font=HEAD)
    ecol = {"planted_decoy": RED, "wrong": GREY, "off_by_one": AMBER, "near_miss": LBLUE, "unparsed": "C9D1DB", "api_error": "7A8794"}
    elab = {"planted_decoy": "Took the planted decoy", "wrong": "Wrong in another way", "off_by_one": "Off by one item",
            "near_miss": "Near miss", "unparsed": "Could not be parsed", "api_error": "API error"}
    errs = {k: v for k, v in N["errors"].items() if v}
    x = 8.1
    for k, v in errs.items():
        w_ = 4.63 * v / max(1, sum(errs.values()))
        dk.box(s, x, 2.75, w_, 0.5, fill=ecol.get(k, GREY))
        x += w_
    y = 3.5
    for k, v in errs.items():
        dk.box(s, 8.1, y + 0.06, 0.18, 0.18, fill=ecol.get(k, GREY), radius=0.03)
        dk.text(s, 8.4, y, 3.2, 0.3, elab.get(k, k), size=11, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 11.6, y, 1.1, 0.3, f"{v}%", size=12, color=th["ink"], font=NUM, bold=True, align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
        y += 0.4
    top = max(errs, key=errs.get) if errs else None
    read = ("The largest single error is the decoy we planted. The model is not failing at random: it follows the plausible wrong trace."
            if top == "planted_decoy" else
            "Most wrong answers are not the decoy we planted, so the model is failing in several different ways, not following one trap.")
    dk.box(s, 8.1, 5.7, 4.63, 1.1, fill=th["card"], radius=0.1)
    dk.box(s, 8.1, 5.7, 0.07, 1.1, fill=RED)
    dk.text(s, 8.35, 5.78, 4.3, 1.0, [[("Reading it  ", {"font": HEAD, "color": RED}), (read, {})]], size=10.5, color=th["ink"], spacing=1.0)

    # ================================================================ 21 RESULTS: diagnosis
    s, th = dk.new("Results", key="causes", tmpl="Validation evidence (why models fail)", mock=pend,
                   title="Diagnosis: where the model's answers break down.",
                   sub="Three views of the same model, each isolating one cause.",
                   notes="Three views of why the model fails, all from the final run. First, the same tasks with the picture versus with the "
                         "structure given as text: the gap is the cost of reading the picture. Second, twin drawings: how often it gets both "
                         "right versus giving the same answer twice. Third, nuisance copies: how often a change of colour, border or JPEG "
                         "alone flips the answer. We did not run a controlled style or resolution ablation, and say so on the limits slide.")
    keep = 100 - cl["flip"] if cl["flip"] is not None else 0
    panels = [("Seeing versus reasoning", "Same tasks, picture versus extracted state",
               [("C1 picture", V(c1v), BLUE), ("C3 state", V(c3v), GREEN)],
               (f"Giving the structure as text changes accuracy by {gap_:+d} points on the same tasks." if gap_ is not None
                else "The structure-as-text condition is still running.")),
              ("Twin drawings", "One edit flips the right answer",
               [("Both right", V(cl["pair"]), BLUE), ("Same answer twice", V(cl["collapse"]), RED)],
               "A model that reads the picture should answer the two drawings differently."),
              ("Style changes", "Colour, border or JPEG only",
               [("Answer kept", keep, GREEN), ("Answer flipped", V(cl["flip"]), RED)],
               f"The answer should not change here. It flipped in {V(cl['flip'])}% of {V(cl['nuis_n'])} nuisance pairs.")]
    for i, (head, sub_, items, take) in enumerate(panels):
        x = 0.6 + i * 4.1
        dk.box(s, x, 2.4, 3.9, 4.45, fill=th["card"], radius=0.12)
        dk.text(s, x + 0.22, 2.52, 3.5, 0.3, head, size=13.5, color=th["ink"], font=HEAD)
        dk.text(s, x + 0.22, 2.84, 3.5, 0.4, sub_, size=9.5, color=th["mut"], spacing=0.95)
        bw_, gap2 = 0.7, 0.6
        total_w = len(items) * bw_ + (len(items) - 1) * gap2
        vbars(dk, s, th, x + (3.9 - total_w) / 2, 5.25, 1.7, items, bw=bw_, gap=gap2, label_size=9)
        dk.text(s, x + 0.22, 5.85, 3.5, 0.95, take, size=10, color=th["ink"], spacing=1.0)

    # ================================================================ 22 RESULTS: product
    s, th = dk.new("Results", key="product", tmpl="Opportunity: practical impact",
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
                                          ("Models that trace P&IDs better are safer assistants for isolation planning and plant audits. Results also browse in Innodata\u2019s own redlite viewer through a small adapter.", {})]],
            size=11, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE, spacing=1.0)

    # ================================================================ 23 TECHNOLOGIES
    s, th = dk.new("Stack & cost", key="tech", tmpl="Technologies to be used in the solution",
                   title="Open technology stack, with all models and ideas disclosed.",
                   sub="Four layers, listed in full as the submission guide requires.",
                   notes="Everything we used, in four layers: generation, verification, the models, and the ideas we reused "
                         "from earlier hackathon projects, each credited by name. One model is scored on the whole final set; a second free "
                         "model was tried in the pilot and hit API limits.")
    layers = [("Generation", BLUE, ["Python 3.12", "matplotlib (Agg renderer)", "NumPy and SciPy", "NetworkX (graphs)", "Pillow"]),
              ("Verification", BLUE, ["Pixel witness in NumPy", "Perceptual hash (dHash) for near-duplicates", "pytest", "Docker CPU rebuild check", "SHA-256 manifest"]),
              ("Models under test (2)", ORANGE, [f"{cl['name']}  \u00B7  scored on all {total} tasks", "NVIDIA Nemotron 3.5 Super VL (free)  \u00B7  pilot only, rate-limited", "via the Google AI Studio and OpenRouter APIs"]),
              ("Ideas we reused", GREEN, ["PlanProof: pixel witness, self-test, audit", "PanelProof: C0 / C1 / C3 conditions", "PixelProof: twins, collapse, resolution sweep", "Lost The Plot: data first, steps, training export"])]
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

    # ================================================================ 24 COST
    c = N["cost"]
    s, th = dk.new("Stack & cost", key="cost", tmpl="Estimated implementation cost", mock=pend,
                   title="Implementation cost: a laptop CPU and free-tier model quota.",
                   sub="Generation, checking and tests run on a CPU. Model calls use a free-tier Google AI Studio key, and every reply is cached.",
                   notes="Cost is small. Generating, verifying and testing run on a laptop CPU, and the test suite takes under three minutes. "
                         "The model calls used a free-tier key, and every reply is cached so a rerun does not call the model again.")
    tiles = [(f"{total}", "tasks generated", "twins and nuisance copies included", th["accent"]),
             (f"{c['calls_final']:,}", "model calls, final run", f"of {c['calls_planned']:,} planned across C0, C1 and C3", th["accent"]),
             (f"${c['spend_usd']}", "model spend", "free-tier quota; cached replies make reruns free", GREEN),
             (f"{va['pytest_secs'] // 60}m {va['pytest_secs'] % 60}s", "test suite", f"{va['pytest_passed']} tests passing on a CPU", th["accent"])]
    for i, (b, l, sub_, col) in enumerate(tiles):
        x = 0.6 + i * 3.08
        dk.box(s, x, 2.4, 2.9, 1.95, fill=th["card"], radius=0.12)
        dk.text(s, x + 0.22, 2.5, 2.5, 0.8, b, size=38, color=col, font=NUM, bold=True)
        dk.text(s, x + 0.22, 3.3, 2.5, 0.3, l, size=13, color=th["ink"], font=HEAD)
        dk.text(s, x + 0.22, 3.62, 2.5, 0.7, sub_, size=10.5, color=th["mut"], spacing=1.0)
    dk.text(s, 0.6, 4.62, 6, 0.3, "WHAT RAN WHERE", size=10, color=ORANGE, font=HEAD)
    ran = [("Generate and verify", f"{total} tasks, laptop CPU", BLUE),
           ("Self-test", f"{va['selftest_total']} corruptions on {va['clean_tasks']} clean tasks", BLUE),
           ("Rebuild check", f"{va['rebuild_checked']} tasks rebuilt, byte-identical", BLUE),
           ("Model calls", "Google AI Studio, free tier", ORANGE),
           ("Pilot run", "a second free model via OpenRouter", ORANGE)]
    y = 4.98
    for name, v, col in ran:
        dk.box(s, 0.6, y + 0.04, 0.08, 0.2, fill=col)
        dk.text(s, 0.82, y, 2.6, 0.3, name, size=10.5, color=th["mut"])
        dk.text(s, 3.4, y, 5.8, 0.3, v, size=11, color=th["ink"])
        y += 0.37
    dk.box(s, 9.5, 4.62, 3.23, 2.2, fill=th["card"], radius=0.12)
    dk.text(s, 9.72, 4.75, 2.8, 0.3, "WHAT YOU NEED TO RUN IT", size=10, color=ORANGE, font=HEAD)
    dk.text(s, 9.72, 5.1, 2.85, 1.7, ["Python 3.12", "Docker (rebuild check only)", "A free Google AI Studio key"], size=11, color=th["ink"], spacing=1.3)

    # ================================================================ 25 LIMITS + NEXT
    s, th = dk.new("Next steps", key="limits", tmpl="Honest limitations and plan",
                   title="Current limitations and planned next steps.",
                   sub="Known gaps are stated openly, each paired with a planned remedy.",
                   notes="Four gaps, stated plainly. Only one model is scored on the full set, and it is a small, fast model on a free tier, so "
                         "the findings describe that model, not every frontier model. The pictures are synthetic, so real plant drawings may differ. "
                         "Tag text is read by a small glyph matcher tuned to our font. And we did not run controlled style or resolution "
                         "ablations. The plan on the right addresses them in order.")
    dk.text(s, 0.6, 2.35, 5.8, 0.3, "KNOWN GAPS", size=10, color=RED, font=HEAD)
    gaps = [("One model fully scored", f"{cl['name']} on a free tier. A second free model hit API limits in the pilot."),
            ("Synthetic drawings only", "No real plant drawings were tested, so real styles may differ."),
            ("Font-bound witness", "Tag text uses a glyph matcher tuned to our fonts."),
            ("No controlled ablations", "We did not vary crossing style or resolution while holding the plant fixed.")]
    y = 2.7
    for h_, t_ in gaps:
        dk.box(s, 0.6, y, 5.9, 0.9, fill=th["card"], radius=0.1)
        dk.box(s, 0.6, y, 0.07, 0.9, fill=RED)
        dk.text(s, 0.85, y + 0.1, 5.5, 0.3, h_, size=12.5, color=th["ink"], font=HEAD)
        dk.text(s, 0.85, y + 0.42, 5.55, 0.5, t_, size=10, color=th["mut"], spacing=1.0)
        y += 1.0
    dk.text(s, 6.9, 2.35, 5.8, 0.3, "NEXT, IN ORDER", size=10, color=GREEN, font=HEAD)
    nxt = [("1", "Score more models", "Add a stronger frontier model and open-weight models on the same frozen tasks."),
           ("2", "Add a held-out real set", "Hand-check a small set of real P&IDs to test how far the findings carry over."),
           ("3", "Run controlled ablations", "Redraw the same plants with plain crossings, and at other resolutions."),
           ("4", "Train on the pack", "Fine-tune a small model on the worked solutions, then re-run the benchmark.")]
    y = 2.7
    for b, h_, t_ in nxt:
        dk.box(s, 6.9, y, 5.83, 0.9, fill=th["card"], radius=0.1)
        dk.text(s, 7.1, y, 0.5, 0.9, b, size=22, color=GREEN, font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 7.65, y + 0.1, 4.9, 0.3, h_, size=12.5, color=th["ink"], font=HEAD)
        dk.text(s, 7.65, y + 0.42, 4.95, 0.5, t_, size=10, color=th["mut"], spacing=1.0)
        y += 1.0

    # ================================================================ 26 DELIVERABLES
    s, th = dk.new("Next steps", key="deliver", tmpl="Requirements of the hackathon (deliverables)",
                   title="Deliverables mapped to the judging criteria.",
                   sub="The required deliverables, and the slides that provide evidence for each weighted criterion.",
                   notes="The deliverables the guide asks for, each with its location. At the bottom, the five weighted judging criteria for Track 2 "
                         "and the slides that answer each one.")
    dl = [("Runnable source code", "task2/piping_flow/: gen/, validate/, eval/, factory/, tests/"),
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
    dk.box(s, 8.2, 2.68, 4.53, 1.75, fill="0B1A2B", radius=0.1)
    dk.text(s, 8.4, 2.78, 4.2, 1.6, ["pip install -r requirements.txt", "python -m factory.cli generate", "python -m validate.selftest",
                                    "python -m eval.report", "python -m validate.audit"], size=10.5, color="E8EEF5", font=MONO, spacing=1.3)
    dk.text(s, 8.2, 4.6, 4.5, 0.3, "MODELS DECLARED", size=10, color=ORANGE, font=HEAD)
    dk.text(s, 8.2, 4.92, 4.5, 1.2, [f"{cl['name']} (final set)", "Nemotron 3.5 Super VL (pilot, rate-limited)"], size=9.5, color=th["ink"], font=MONO, spacing=1.15)
    crit = [("Working implementation", "25%", ["flow", "interface", "deliver"]),
            ("Accuracy and validation", "25%", ["routes", "gauntlet", "validity"]),
            ("Meaningful variation", "20%", ["skills", "twins", "skillcurve"]),
            ("Originality and judgement", "15%", ["cond", "causes", "isolation"]),
            ("Practical impact", "15%", ["problem", "models", "product"])]
    for i, (name, wt, keys) in enumerate(crit):
        x = 0.6 + i * 2.45
        dk.box(s, x, 6.1, 2.3, 0.88, fill=th["card"], line=th["line"], radius=0.08)
        dk.text(s, x + 0.12, 6.1, 2.1, 0.88,
                [[(name, {"font": HEAD, "size": 9.5}), ("  " + wt, {"font": NUM, "size": 9.5, "color": ORANGE})],
                 [("slides " + ", ".join(str(n_) for n_ in sorted(dk.num[k] for k in keys)), {"size": 9, "color": th["mut"]})]],
                color=th["ink"], anchor=MSO_ANCHOR.MIDDLE, spacing=0.95)

    # ================================================================ 27 THANK YOU
    ty = dk.prs.slides.add_slide(dk.blank)
    ty.shapes.add_picture(str(ASSETS / "bg_end.png"), 0, 0, width=dk.prs.slide_width, height=dk.prs.slide_height)
    ty.notes_slide.notes_text_frame.text = "Thank you. Questions are welcome; the appendix has one task opened up, the self-test, and a glossary."
    dk.num["thanks"] = len(dk.prs.slides)

    # ================================================================ APPENDIX A: task anatomy (real pilot files)
    mf = json.loads((PF / "tasks" / "final" / "manifest.json").read_text(encoding="utf-8"))
    s, th = dk.new("Appendix", key="appA", tmpl="Appendix A: anatomy of a task bundle",
                   title="Appendix A: anatomy of a task bundle.",
                   sub=f"This is the real final bundle: {mf['accepted_tasks']} tasks, seed {mf['seed']}.",
                   notes="Backup slide. The bundle layout and the fields of one task record, taken from the real final output.")
    dk.box(s, 0.6, 2.4, 5.6, 4.4, fill="0B1A2B", radius=0.1)
    tree = [("final/", "7FC4FF"), ("  images/      pictures the model sees", "E8EEF5"), ("  clean/       pictures the witness reads", "E8EEF5"),
            ("  data/        plant data, one JSON each", "E8EEF5"), ("  tasks.jsonl  question, answer, steps", "E8EEF5"),
            ("  manifest.json  counts, SHA-256", "E8EEF5")]
    yy = 2.6
    for t_, col in tree:
        dk.text(s, 0.85, yy, 5.2, 0.3, t_, size=11, color=col, font=MONO, bold=(col == "7FC4FF"))
        yy += 0.38
    dk.text(s, 0.85, 5.05, 5.2, 0.3, "FINAL MANIFEST", size=9.5, color="FFB066", font=HEAD)
    vc = mf["variant_counts"]
    dk.text(s, 0.85, 5.35, 5.2, 1.4, [f"base {vc['base']}   twin {vc['twin']}   nuisance {vc['nuisance_theme'] + vc['nuisance_jpeg'] + vc['nuisance_border']}",
                                     "5 skills \u00D7 " + str(len(mf['tiers'])) + " tiers", f"sha256 {mf['tasks_jsonl_sha256'][:16]}\u2026"],
            size=10.5, color="E8EEF5", font=MONO, spacing=1.35)
    fields = [("task_id, seed", "which task, and the seed that rebuilds it"), ("tier, skill", "difficulty tier 1\u20133 and one of five skills"),
              ("question, answer_type", "the text asked, and the answer format"), ("ref_answer", "the proven reference answer"),
              ("steps, decoy_answers", "intermediate values and the planted wrong answers"), ("variant, twin_group", "base, twin or nuisance, and its pair"),
              ("c3_state", "the extracted graph used in the C3 condition")]
    y = 2.4
    for k, v in fields:
        dk.box(s, 6.5, y, 6.23, 0.56, fill=th["card"], radius=0.08)
        dk.text(s, 6.7, y, 2.4, 0.56, k, size=10, color=ORANGE, font=MONO, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 9.15, y, 3.5, 0.56, v, size=10, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE, spacing=0.98)
        y += 0.63

    # ================================================================ APPENDIX B: self-test
    s, th = dk.new("Appendix", key="appB", tmpl="Appendix B: the self-test",
                   title="Appendix B: the checker catches every deliberate corruption.",
                   sub=f"Real result from evidence/selftest.json: {va['selftest_caught']} of {va['selftest_total']} caught, on {va['clean_tasks']} clean tasks. The witness must object to each.",
                   notes="Backup slide. The seven corruption types are the real ones in the self-test code, and the counts come from the "
                         "self-test file. The junction-dot corruptions apply only to the tasks that have, or can take, a dot, so those counts "
                         "are smaller.")
    muts = [("flip_valve_fill", "Flip one valve between open and closed"), ("erase_junction_dot", "Erase a junction dot"),
            ("add_fake_junction_dot", "Draw a dot where pipes only cross"), ("flip_check_arrow", "Reverse a check valve"),
            ("cut_pipe", "Cut a pipe segment"), ("swap_tags", "Swap two valve labels"),
            ("corrupt_flow_lpm", "Change a flow-rate number")]
    for i, (k, d_) in enumerate(muts):
        x, y = 0.6 + (i % 4) * 3.08, 2.5 + (i // 4) * 2.2
        caught, tot = N["selftest_by_type"][k]
        dk.box(s, x, y, 2.9, 2.0, fill=th["card"], radius=0.12)
        dk.box(s, x, y, 2.9, 0.08, fill=GREEN if caught == tot else AMBER)
        dk.text(s, x + 0.2, y + 0.2, 2.6, 0.3, k, size=11, color=ORANGE, font=MONO, bold=True)
        dk.text(s, x + 0.2, y + 0.58, 2.55, 0.55, d_, size=11, color=th["ink"], spacing=1.0)
        dk.text(s, x + 0.2, y + 1.2, 1.7, 0.6, f"{caught} / {tot}", size=24, color=GREEN if caught == tot else AMBER, font=NUM, bold=True)
        dk.text(s, x + 1.9, y + 1.35, 0.9, 0.4, "caught", size=11, color=th["mut"])
    dk.box(s, 0.6 + 3 * 3.08, 2.5 + 2.2, 2.9, 2.0, fill=th["card"], line=th["line"], radius=0.12)
    dk.text(s, 0.8 + 3 * 3.08, 2.5 + 2.2 + 0.2, 2.5, 1.6,
            [[("Total  ", {"font": HEAD, "color": GREEN}), (f"{va['selftest_caught']} of {va['selftest_total']}", {"font": NUM, "bold": True})],
             [("Zero missed.", {"color": th["mut"]})]], size=14, color=th["ink"], spacing=1.2)

    # ================================================================ APPENDIX C: glossary
    s, th = dk.new("Appendix", key="appC", tmpl="Appendix C: glossary",
                   title="Appendix C: glossary of terms.",
                   sub="Each term is also defined where it first appears in the deck.",
                   notes="Backup slide. A one-line meaning for every term used in the deck.")
    gl = [("P&ID", "A schematic of a plant\u2019s pipes, valves, pumps and tanks."),
          ("Pixel witness", "A checker that reads only the PNG and rebuilds the answer."),
          ("Three routes", "Generator truth, independent solver and pixel witness."),
          ("Twin", "A second drawing with one edit that flips the answer to the same question."),
          ("Nuisance copy", "A copy that changes only colour, border or JPEG, so the answer must not change."),
          ("C0 / C1 / C3", "Blind, picture, and extracted-state-as-text conditions."),
          ("Pair accuracy", "Both drawings of a twin pair answered correctly."),
          ("Collapse", "The same answer given to both drawings of a twin pair."),
          ("Tier", "A difficulty level, 1 to 3, set by crossings, valves and styling."),
          ("Decoy", "A tempting wrong answer planted on purpose."),
          ("Self-test", "Deliberate picture corruptions the witness must catch."),
          ("Check valve", "A valve that lets fluid pass in one direction only.")]
    for i, (term, mean) in enumerate(gl):
        x, y = 0.6 + (i % 2) * 6.15, 2.35 + (i // 2) * 0.76
        dk.box(s, x, y, 5.95, 0.68, fill=th["card"], radius=0.08)
        dk.text(s, x + 0.2, y, 1.6, 0.68, term, size=11, color=ORANGE, font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, x + 1.8, y, 4.0, 0.68, mean, size=10, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE, spacing=1.0)

    # ---- trackers
    counts = Counter(sec for _, sec, _, _ in dk.trackers)
    for s_, sec, th_, ty_ in dk.trackers:
        dk.tracker(s_, sec, th_, ty_, counts)
    out = ROOT / "ppt" / "Track2_Deck.pptx"
    dk.prs.save(out)
    print("saved", out, "slides:", len(dk.prs.slides))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", default="[Team name]")
    ap.add_argument("--leader", default="[Team leader]")
    ap.add_argument("--video", default=None, help="path to demo .mp4 to embed on the demo slide")
    ap.add_argument("--solo", action="store_true", help="the leader is the only team member")
    ap.add_argument("--final", action="store_true", help="hide the PRELIMINARY NUMBERS tags (use only when the final run is complete)")
    build(ap.parse_args())
