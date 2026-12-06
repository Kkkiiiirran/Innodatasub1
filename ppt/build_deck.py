"""Build the Track 1 deck from our real evidence.

The story follows the Innodata "IDEA SUBMISSION" template (problem statement, brief,
opportunity/USP, features, process flow, wireframes, architecture, technologies,
cost, deliverables) and every number is read from the pipeline output:

  runs/click_8_5_1/evidence/summary.json   validation, mutation, matrix
  runs/click_8_5_1/evidence/harbor_jobs/   Harbor trial logs (first-run scores, timings)
  runs/click_8_5_1/tasks/                  the task packages themselves
  .cache/llm/                              every model call (count per model and purpose)

    python ppt/build_deck.py --team "Team" --leader "Name" [--video ppt/demo.mp4]

Output: ppt/Track1_Deck.pptx
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import statistics
from collections import Counter
from datetime import datetime
from pathlib import Path

from lxml import etree
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / "runs" / "click_8_5_1"
ASSETS = ROOT / "ppt" / "assets"


def rgb(h: str) -> RGBColor:
    h = h.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


# ------------------------------------------------------------------ visual code
# orange = a model is involved, blue = plain code / Docker, green = passed,
# amber = warning, red = a gap or failure.
BLACK = "000000"
BLUE = "176EB7"
ORANGE = "D88237"
GREEN = "1E9E6A"
RED = "D14B4B"
AMBER = "E0A030"

LIGHT = dict(bg="FFFFFF", ink="0B1220", mut="5B6675", card="F2F5F9", line="DCE2EA",
             bar_off="D3DAE3", accent=BLUE, good=GREEN)
DARK = dict(bg="0B1A2B", ink="FFFFFF", mut="9FB0C3", card="132A42", line="26425F",
            bar_off="2A4560", accent="4FA3E3", good="3DD598")

HEAD = "Segoe UI Semibold"
BODY = "Segoe UI"
NUM = "Bahnschrift"
MONO = "Consolas"
SYM = "Segoe UI Symbol"
LOGO = ASSETS / "logo.png"

# Track 2 deck uses its own theme (navy + serif headings). It sets DECK_THEME=t2 before importing
# this module, so running this file directly still produces the unchanged Track 1 look.
if os.environ.get("DECK_THEME") == "t2":
    BLACK = "12264A"                       # header bar, table headers, dark cards
    BLUE, ORANGE, GREEN, RED, AMBER = "2D5BB5", "DE7A2E", "1B9B6B", "D0453F", "E2A526"
    LIGHT = dict(bg="FAF8F4", ink="12264A", mut="5A6578", card="F1EEE8", line="DDD8CC",
                 bar_off="D9D4C8", accent=BLUE, good=GREEN)
    DARK = dict(bg="0D1D3A", ink="FFFFFF", mut="A9B7CC", card="15294B", line="2A416A",
                bar_off="2D4570", accent="6B9BE8", good="3DD598")
    HEAD, BODY, NUM = "Cambria", "Calibri", "Cambria"
    LOGO = ASSETS / "logo_navy.png"
elif os.environ.get("DECK_THEME") == "t2dark":
    # Track 2 deck, WarehouseRoute: dark theme. Colours are lifted so they read on a dark ground.
    BLACK = "060E1C"
    BLUE, ORANGE, GREEN, RED, AMBER = "3F7FE0", "EE7F2D", "22A872", "E5534B", "EDB13A"
    LIGHT = dict(bg="0B1628", ink="F1F4F9", mut="9DAEC6", card="13233D", line="26405F",
                 bar_off="2A4163", accent="6BA6F5", good="3DD598")
    DARK = dict(bg="050B16", ink="FFFFFF", mut="A9B7CC", card="0F1D33", line="22385A",
                bar_off="2D4570", accent="6BA6F5", good="3DD598")
    HEAD, BODY, NUM = "Cambria", "Calibri", "Cambria"
    LOGO = ASSETS / "logo_dark.png"

SECTIONS = ["Intro", "Problem", "Idea", "Architecture", "Example", "Demo", "Results",
            "Stack & cost", "Next steps"]
SEC = {n: i for i, n in enumerate(SECTIONS)}


# ------------------------------------------------------------------ data
def short(slug: str) -> str:
    return slug.replace("click-", "")


def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def load_data():
    s = json.loads((RUN / "evidence" / "summary.json").read_text(encoding="utf-8"))
    tasks = s["tasks"]
    d = {"raw": s, "tasks": tasks, "n": len(tasks)}
    d["p2p"] = s["pass_to_pass_baseline_count"]
    d["validated"] = sum(1 for t in tasks if t["nop_reward"] == 0.0 and t["oracle_reward"] == 1.0 and t["harbor_lint_ok"])
    d["f2p_total"] = sum(t["fail_to_pass_count"] for t in tasks)
    muts = [m for t in tasks for m in t["mutations"]]
    d["mut_total"] = len(muts)
    d["mut_killed"] = sum(1 for m in muts if m["killed"])
    d["mut_mean"] = s["summary"]["average_mutation_kill_rate"]
    d["survivors"] = [(t["slug"], m) for t in tasks for m in t["mutations"] if not m["killed"]]
    d["audit_flagged"] = [t for t in tasks if not t["blind_audit_passed"]]
    d["strengthen_runs"] = sum(t.get("strengthen_attempts", 0) for t in tasks)
    mat = s["orthogonality_matrix"]
    d["slugs"] = [t["slug"] for t in tasks]
    d["matrix"] = [[mat[a][b] for b in d["slugs"]] for a in d["slugs"]]
    n = len(d["slugs"])
    d["matrix_clean"] = all(d["matrix"][i][j] == (1.0 if i == j else 0.0) for i in range(n) for j in range(n))
    d["llm_calls"] = s["llm_usage"]["api_calls"]
    d["models"] = s["llm_usage"]["models_used"]
    d["base_commit"] = s["base_commit"]

    # Harbor trials: first oracle score per task, run counts, durations
    jobs = RUN / "evidence" / "harbor_jobs"
    first, oracle_runs, nop_runs, secs = {}, 0, 0, []
    for t in tasks:
        runs = []
        for p in glob.glob(str(jobs / f"{t['slug']}-oracle-try*" / "*" / "result.json")):
            try:
                r = json.loads(Path(p).read_text(encoding="utf-8"))
                rew = (r.get("verifier_result") or {}).get("rewards", {}).get("reward")
                if rew is not None:
                    runs.append((os.path.getmtime(p), float(rew)))
            except Exception:
                pass
        oracle_runs += len(runs)
        if runs:
            first[t["slug"]] = sorted(runs)[0][1]
    for p in glob.glob(str(jobs / "*" / "*" / "result.json")):
        try:
            r = json.loads(Path(p).read_text(encoding="utf-8"))
            if "-nop" in Path(p).parts[-3]:
                nop_runs += 1
            if r.get("started_at") and r.get("finished_at"):
                secs.append((_dt(r["finished_at"]) - _dt(r["started_at"])).total_seconds())
        except Exception:
            pass
    d.update(first_oracle=first, oracle_runs=oracle_runs, nop_runs=nop_runs, trial_secs=secs)
    d["first_pass"] = sum(1 for v in first.values() if v == 1.0)
    d["trial_median"] = statistics.median(secs) if secs else 0.0
    d["trial_total_min"] = sum(secs) / 60 if secs else 0.0

    # model calls per model and per purpose
    by_model, by_purpose = Counter(), Counter()
    for f in glob.glob(str(ROOT / ".cache" / "llm" / "*.json")):
        try:
            j = json.loads(Path(f).read_text(encoding="utf-8"))
        except Exception:
            continue
        by_model[(j.get("model") or "?").split("/")[-1].replace(":free", "")] += 1
        tag = j.get("tag", "")
        if tag.startswith("contract"):
            by_purpose["Plan the feature"] += 1
        elif tag.startswith("tests"):
            by_purpose["Write request + tests"] += 1
        elif tag.startswith("edits"):
            by_purpose["Write the patch"] += 1
        elif tag.startswith("blind_audit"):
            by_purpose["Blind-reader check"] += 1
        elif tag.startswith("repair") or tag.startswith("strengthen"):
            by_purpose["Repairs"] += 1
        else:
            by_purpose["Other"] += 1
    d["by_model"], d["by_purpose"] = by_model, by_purpose

    # worked example: first task
    t0 = tasks[0]
    tdir = RUN / "tasks" / t0["slug"]
    diff = tdir / "solution" / "reference.diff"
    d["ex"] = {
        "task": t0,
        "added_lines": sum(1 for ln in diff.read_text(encoding="utf-8").splitlines()
                           if ln.startswith("+") and not ln.startswith("+++")) if diff.exists() else 0,
        "dir": tdir,
    }
    return d


# ------------------------------------------------------------------ drawing kit
class Deck:
    def __init__(self, data, args):
        self.d, self.args = data, args
        self.prs = Presentation()
        self.prs.slide_width = Inches(13.333)
        self.prs.slide_height = Inches(7.5)
        self.blank = self.prs.slide_layouts[6]
        self.trackers = []           # (slide, section_idx, theme, y)
        self.num = {}                # key -> slide number
        self.footer = "Track 1 \u00B7 Coding Task Factory \u00B7 pallets/click 8.5.1"

    # ---- primitives
    def box(self, s, x, y, w, h, fill=None, line=None, lw=0.75, radius=None, shape=None):
        shp = s.shapes.add_shape(shape or (MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE),
                                 Inches(x), Inches(y), Inches(w), Inches(h))
        if radius and shp.adjustments:
            shp.adjustments[0] = min(0.5, radius / min(w, h))
        if fill:
            shp.fill.solid(); shp.fill.fore_color.rgb = rgb(fill)
        else:
            shp.fill.background()
        if line:
            shp.line.color.rgb = rgb(line); shp.line.width = Pt(lw)
        else:
            shp.line.fill.background()
        shp.shadow.inherit = False
        return shp

    def text(self, s, x, y, w, h, paras, size=14, color="0B1220", font=BODY, bold=False,
             align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, spacing=1.0, space_after=0):
        tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        tf.vertical_anchor = anchor
        if isinstance(paras, str):
            paras = [paras]
        for i, p in enumerate(paras):
            para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            para.alignment = align
            para.line_spacing = spacing
            para.space_after = Pt(space_after)
            runs = [(p, {})] if isinstance(p, str) else p
            for txt, o in runs:
                r = para.add_run()
                r.text = txt
                f = r.font
                f.name = o.get("font", font)
                f.size = Pt(o.get("size", size))
                f.bold = o.get("bold", bold)
                f.color.rgb = rgb(o.get("color", color))
        return tb

    def arrow(self, s, pts, color=BLUE, w=1.75, head=True, dash=False):
        """Orthogonal polyline; arrowhead on the last segment."""
        for i in range(len(pts) - 1):
            (x1, y1), (x2, y2) = pts[i], pts[i + 1]
            c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
            c.line.color.rgb = rgb(color)
            c.line.width = Pt(w)
            if dash:
                c.line.dash_style = MSO_LINE.DASH
            if head and i == len(pts) - 2:
                ln = c.line._get_or_add_ln()
                tail = etree.SubElement(ln, qn("a:tailEnd"))
                tail.set("type", "triangle"); tail.set("w", "med"); tail.set("len", "med")

    def gradient_stripe(self, s, y, h):
        shp = self.box(s, 0, y, 13.333, h, fill=BLUE)
        shp.fill.gradient()
        shp.fill.gradient_angle = 0
        st = shp.fill.gradient_stops
        st[0].color.rgb = rgb(BLUE); st[0].position = 0
        st[1].color.rgb = rgb(ORANGE); st[1].position = 1

    def chip(self, s, x, y, term, meaning, w, th, h=0.42):
        """Definition chip: a term in mono, then its plain-words meaning."""
        self.box(s, x, y, w, h, fill=th["card"], line=th["line"], radius=0.1)
        self.text(s, x + 0.15, y, w - 0.3, h,
                  [[(term + "  ", {"font": MONO, "bold": True, "color": ORANGE, "size": 10.5}),
                    (meaning, {"size": 10.5, "color": th["ink"]})]], anchor=MSO_ANCHOR.MIDDLE)

    # ---- chrome
    def tracker(self, s, idx, th, y, counts):
        left, width, gap = 0.6, 12.133, 0.07
        usable = width - gap * (len(SECTIONS) - 1)
        total = sum(counts.get(i, 1) for i in range(len(SECTIONS)))
        raw = [max(usable * counts.get(i, 1) / total, 1.0) for i in range(len(SECTIONS))]
        sc = usable / sum(raw)
        x = left
        for i, name in enumerate(SECTIONS):
            w = raw[i] * sc
            if i < idx:
                col, tcol = th["accent"], th["mut"]
            elif i == idx:
                col, tcol = ORANGE, ORANGE
            else:
                col, tcol = th["bar_off"], th["mut"]
            self.text(s, x, y, w, 0.2, ("\u25CF " if i == idx else "") + name, size=9.5, color=tcol,
                      font=HEAD if i == idx else BODY)
            self.box(s, x, y + 0.24, w, 0.045, fill=col)
            x += w + gap

    def new(self, section, key=None, tmpl=None, title=None, sub=None, dark=False, notes=None):
        s = self.prs.slides.add_slide(self.blank)
        th = DARK if dark else LIGHT
        s.background.fill.solid(); s.background.fill.fore_color.rgb = rgb(th["bg"])
        n = len(self.prs.slides)
        if key:
            self.num[key] = n
        self.box(s, 0, 0, 13.333, 0.62, fill=BLACK)
        s.shapes.add_picture(str(LOGO), Inches(0.5), Inches(0.08), height=Inches(0.46))
        self.text(s, 8.2, 0.14, 4.63, 0.36, "Innodata AI Hackathon", size=16, color="FFFFFF", font=HEAD,
                  align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
        self.gradient_stripe(s, 7.42, 0.08)
        self.text(s, 0.6, 7.12, 5.4, 0.2, self.footer, size=9, color=th["mut"])
        if tmpl:
            self.text(s, 6.0, 7.12, 5.8, 0.2, f"Idea template: {tmpl}", size=9, color=th["mut"], align=PP_ALIGN.RIGHT)
        self.text(s, 11.9, 7.12, 0.83, 0.2, str(n), size=9, color=th["mut"], align=PP_ALIGN.RIGHT)
        if title:
            self.text(s, 0.6, 1.12, 12.1, 0.6, title, size=26, color=th["ink"], font=HEAD)
        if sub:
            self.text(s, 0.6, 1.72, 12.1, 0.5, sub, size=13.5, color=th["mut"])
        if notes:
            s.notes_slide.notes_text_frame.text = notes
        self.trackers.append((s, SEC[section], th, 0.74))
        return s, th


def stat(deck, s, th, x, y, w, big, label, color=None, size=44):
    deck.text(s, x, y, w, size / 72 * 1.25, big, size=size, color=color or th["accent"], font=NUM, bold=True)
    deck.text(s, x, y + size / 72 * 1.3, w, 0.6, label, size=12, color=th["mut"])


# ------------------------------------------------------------------ build
def build(args):
    d = load_data()
    dk = Deck(d, args)
    n, tasks = d["n"], d["tasks"]
    P = d["p2p"]
    ex = d["ex"]
    t0 = ex["task"]

    # ================================================================ 1 COVER
    s = dk.prs.slides.add_slide(dk.blank)
    dk.num["cover"] = 1
    s.shapes.add_picture(str(ASSETS / "banner.png"), 0, 0, width=Inches(13.333))
    dk.gradient_stripe(s, 7.42, 0.08)
    dk.text(s, 0.6, 4.55, 6.6, 0.3, "Track 1 \u00B7 Coding Task Factory", size=14, color=ORANGE, font=HEAD)
    dk.text(s, 0.6, 4.88, 6.8, 1.0, "We don\u2019t just generate benchmark tasks. We prove them.",
            size=27, color="0B1220", font=HEAD, spacing=0.95)
    dk.text(s, 0.6, 5.95, 6.8, 0.3, [[("Team  ", {"bold": True, "color": ORANGE}), (args.team, {}),
                                      ("     Team leader  ", {"bold": True, "color": ORANGE}), (args.leader, {})]],
            size=11.5, color="0B1220")
    dk.text(s, 0.6, 6.3, 6.8, 0.8,
            [[("Problem statement  ", {"bold": True, "color": ORANGE}),
              ("Tasks that test AI coding agents are written by hand, and nothing proves each one is fair, "
               "solvable and different from the others.", {})]],
            size=11.5, color="5B6675", spacing=1.05)
    for x, (big, lab) in zip([7.75, 9.55, 11.35],
                             [(f"{d['validated']}/{n}", ["tasks pass", "nop 0.0 \u2192 oracle 1.0"]),
                              (f"{d['mut_mean']*100:.0f}%", ["planted bugs caught", "by our own tests"]),
                              (f"{P:,}", ["existing tests guard", "every task"])]):
        dk.text(s, x, 4.55, 1.9, 0.9, big, size=40, color=BLUE, font=NUM, bold=True)
        dk.text(s, x, 5.4, 1.75, 0.6, lab, size=11, color="5B6675")
    cx = 7.75
    for chip, wd in [("Docker", 0.95), ("Harbor 0.25.x", 1.5), ("Python 3.12", 1.35), ("pytest", 0.9)]:
        dk.box(s, cx, 6.4, wd, 0.4, fill="F2F5F9", radius=0.2)
        dk.text(s, cx, 6.4, wd, 0.4, chip, size=10.5, color="0B1220", font=HEAD, align=PP_ALIGN.CENTER,
                anchor=MSO_ANCHOR.MIDDLE)
        cx += wd + 0.12
    dk.trackers.append((s, SEC["Intro"], LIGHT, 4.18))
    s.notes_slide.notes_text_frame.text = (
        "We built a factory that reads a software repository and turns it into five coding tasks for AI agents. "
        "The difference is that it also proves each task works. Five of five pass the official check, our own tests catch "
        f"{d['mut_mean']*100:.0f} percent of deliberately broken solutions, and every task protects {P:,} existing tests.")

    # ================================================================ 2 PROBLEM: anatomy
    s, th = dk.new("Problem", key="problem", tmpl="Problem statement",
                   title="A coding benchmark task has four parts, and they must all agree.",
                   sub="An AI coding agent is graded on tasks like this one. If any part disagrees with another, the grade means nothing.",
                   notes="First, what is a task. It has four parts: a feature request the agent reads, the starting code, a reference "
                         "solution we know works, and tests that decide pass or fail. All four have to agree. Three things commonly go wrong.")
    parts = [("1", "Feature request", "What the agent reads: a plain-language spec of the new behaviour.", "instruction.md"),
             ("2", "Starting code", "The real repository, frozen at one commit where every test passes.", "environment/"),
             ("3", "Reference solution", "A patch that we know implements the request.", "solution/"),
             ("4", "Tests", "New tests that must flip from fail to pass, plus existing tests that must stay green.", "tests/")]
    for i, (num, head, body, f) in enumerate(parts):
        x = 0.6 + i * 3.08
        dk.box(s, x, 2.45, 2.9, 1.85, fill=th["card"], radius=0.12)
        dk.box(s, x, 2.45, 2.9, 0.08, fill=BLUE)
        dk.text(s, x + 0.2, 2.62, 0.5, 0.4, num, size=22, color=BLUE, font=NUM, bold=True)
        dk.text(s, x + 0.65, 2.68, 2.1, 0.35, head, size=14.5, color=th["ink"], font=HEAD)
        dk.text(s, x + 0.2, 3.12, 2.5, 0.8, body, size=11.5, color=th["mut"], spacing=1.0)
        dk.text(s, x + 0.2, 3.95, 2.5, 0.25, f, size=10, color=ORANGE, font=MONO, bold=True)
    dk.box(s, 0.6, 4.5, 12.1, 0.02, fill=th["line"])
    dk.box(s, 4.9, 4.38, 3.5, 0.28, fill=th["bg"])
    dk.text(s, 4.9, 4.38, 3.5, 0.28, "THREE WAYS IT GOES WRONG", size=10, color=RED, font=HEAD,
            align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    breaks = [("The request gives the answer away", "If tests or code are copied into the request, the task is trivial and nothing is measured."),
              ("The tests pass without the feature", "A weak test suite scores an attempt that did nothing as a success."),
              ("The solution breaks existing behaviour", "The new feature works, but something that worked before no longer does.")]
    for i, (h_, b_) in enumerate(breaks):
        x = 0.6 + i * 4.1
        dk.box(s, x, 4.85, 3.9, 1.35, fill=th["card"], radius=0.1)
        dk.box(s, x, 4.85, 0.07, 1.35, fill=RED)
        dk.text(s, x + 0.25, 4.97, 3.5, 0.3, h_, size=13, color=th["ink"], font=HEAD)
        dk.text(s, x + 0.25, 5.32, 3.5, 0.85, b_, size=11, color=th["mut"], spacing=1.0)
    dk.chip(s, 0.6, 6.45, "Harbor", "the organisers\u2019 framework. It builds each task in Docker and grades an agent\u2019s attempt.", 12.1, th)

    # ================================================================ 3 PROBLEM: proof
    s, th = dk.new("Problem", key="proof", tmpl="Problem statement",
                   title="Drafted by a model, only 1 of 5 tasks worked the first time.",
                   sub="We had our models draft five tasks and ran each through the official Harbor check. This is how the first drafts scored.",
                   notes="Here is the evidence that this is a real problem. We had models draft five tasks and ran each through the "
                         "official check. Only one scored a full 1.0 on the first run. The others were close but wrong in small ways: "
                         "a missing edge case, a broken existing test, a test that already passed. That is why we added gates.")
    steps = [("nop", "Change nothing", "The new tests must fail and existing tests must pass. Score must be 0.0."),
             ("oracle", "Apply our solution", "Every new and existing test must pass. Score must be 1.0."),
             ("any break", "One existing test fails", "The score drops to 0.0, even if the new feature works.")]
    dk.text(s, 0.6, 2.4, 5.8, 0.3, "THE OFFICIAL CHECK", size=10, color=ORANGE, font=HEAD)
    y = 2.78
    for term, head, body in steps:
        dk.box(s, 0.6, y, 5.9, 1.08, fill=th["card"], radius=0.1)
        dk.text(s, 0.82, y + 0.12, 1.5, 0.3, term, size=12, color=ORANGE, font=MONO, bold=True)
        dk.text(s, 2.2, y + 0.1, 4.2, 0.3, head, size=13.5, color=th["ink"], font=HEAD)
        dk.text(s, 2.2, y + 0.45, 4.2, 0.6, body, size=11, color=th["mut"], spacing=1.0)
        y += 1.22
    dk.text(s, 7.0, 2.4, 5.7, 0.3, "FIRST RUN OF EACH DRAFTED TASK: ORACLE SCORE", size=10, color=ORANGE, font=HEAD)
    y = 2.8
    for t in tasks:
        v = d["first_oracle"].get(t["slug"], 0.0)
        dk.text(s, 7.0, y + 0.04, 2.3, 0.3, short(t["slug"]), size=10.5, color=th["mut"], font=MONO)
        dk.box(s, 9.4, y, 2.5, 0.32, fill=th["card"], radius=0.05)
        if v > 0:
            dk.box(s, 9.4, y, max(0.08, 2.5 * v), 0.32, fill=GREEN if v == 1.0 else AMBER, radius=0.05)
        dk.text(s, 11.95, y + 0.02, 0.8, 0.3, f"{v:.2f}", size=12, color=th["ink"], font=NUM, bold=True, align=PP_ALIGN.RIGHT)
        y += 0.45
    dk.text(s, 7.0, 5.08, 5.7, 0.25, "Only a score of 1.00 counts as a working task.", size=10, color=th["mut"])
    stat(dk, s, th, 7.0, 5.45, 2.2, f"{d['first_pass']} of {n}", "worked first time", color=RED, size=34)
    dk.text(s, 9.35, 5.5, 0.6, 0.6, "\u2192", size=34, color=th["mut"], font=NUM)
    stat(dk, s, th, 10.1, 5.45, 2.6, f"{d['validated']} of {n}", f"after repair ({d['oracle_runs']} oracle runs)", color=GREEN, size=34)

    # ================================================================ 4 IDEA: brief
    s, th = dk.new("Idea", key="brief", tmpl="Brief about the idea",
                   title="Point the factory at a repo, and get five proven tasks back.",
                   sub="One pinned release of Click goes in. Five ready-to-grade task folders and an evidence report come out.",
                   notes="This is the whole idea in one picture. A pinned repository goes in. The factory plans five different features, "
                         "writes the request, tests and solution, packages them for Harbor, and proves each one in Docker. "
                         "Out come five task folders and a report a reviewer can open.")
    dk.box(s, 0.6, 2.45, 3.0, 3.3, fill=BLACK, radius=0.12)
    dk.text(s, 0.85, 2.62, 2.5, 0.3, "INPUT", size=10, color=ORANGE, font=HEAD)
    dk.text(s, 0.85, 3.0, 2.6, 2.6, [[("pallets/click", {"size": 17, "font": HEAD})], [("release 8.5.1", {"size": 12})],
                                     [("commit " + d["base_commit"][:8] + "\u2026", {"font": MONO, "size": 11, "color": "8FA4BA"})],
                                     [("", {})], [(f"{P:,}", {"size": 30, "font": NUM, "bold": True, "color": "3DD598"})],
                                     [("existing tests, all passing", {"size": 11, "color": "9FB0C3"})]],
            color="FFFFFF", space_after=3)
    dk.arrow(s, [(3.65, 4.1), (4.25, 4.1)], color=th["mut"], w=2.25)
    dk.box(s, 4.3, 2.45, 4.7, 3.3, fill=th["card"], radius=0.12)
    dk.text(s, 4.55, 2.62, 4, 0.3, "THE FACTORY", size=10, color=ORANGE, font=HEAD)
    fac = [("1", "Plan five different areas of the code", BLUE), ("2", "Write request, tests and solution", ORANGE),
           ("3", "Package each task for Harbor", BLUE), ("4", "Prove it in Docker, then attack it", BLUE)]
    y = 3.0
    for num, label, col in fac:
        dk.box(s, 4.55, y, 4.2, 0.6, fill=th["bg"], line=th["line"], radius=0.08)
        dk.box(s, 4.55, y, 0.07, 0.6, fill=col)
        dk.text(s, 4.78, y, 0.4, 0.6, num, size=17, color=col, font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 5.2, y, 3.5, 0.6, label, size=12, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        y += 0.68
    dk.arrow(s, [(9.05, 4.1), (9.65, 4.1)], color=th["mut"], w=2.25)
    dk.box(s, 9.7, 2.45, 3.03, 3.3, fill=th["card"], radius=0.12)
    dk.text(s, 9.95, 2.62, 2.6, 0.3, "OUTPUT", size=10, color=ORANGE, font=HEAD)
    dk.text(s, 9.95, 2.98, 2.7, 1.7, [short(sl) + "/" for sl in d["slugs"]], size=10.5, color=th["ink"], font=MONO, spacing=1.15)
    dk.box(s, 9.95, 4.78, 2.55, 0.8, fill=GREEN, radius=0.08)
    dk.text(s, 9.95, 4.78, 2.55, 0.8, ["evidence report", "numbers + logs"], size=11, color="FFFFFF", font=HEAD,
            align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    dk.box(s, 0.6, 6.0, 12.13, 0.85, fill=th["card"], radius=0.1)
    dk.box(s, 0.6, 6.0, 0.07, 0.85, fill=ORANGE)
    dk.text(s, 0.9, 6.0, 11.6, 0.85,
            [[("In one sentence  ", {"font": HEAD, "color": ORANGE}),
              ("An automated pipeline reads a repository and writes realistic new-feature tasks in the Harbor format, "
               "then checks every task in Docker before it ships.", {})]],
            size=12.5, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE, spacing=1.05)

    # ================================================================ 5 IDEA: opportunity / USP
    s, th = dk.new("Idea", key="usp", tmpl="Opportunity: how it differs, how it solves the problem, USP",
                   title="Every task ships with proof, unlike hand-written or prompted ones.",
                   sub="The opportunity is a task set a judge can trust without re-checking each file by hand.",
                   notes="Three questions from the template. How is it different: tasks are proven, not just written. How does it solve "
                         "the problem: weak drafts are repaired or rejected automatically. Our unique selling point is the evidence that "
                         "arrives with every task. The table is our own qualitative comparison, not a measured benchmark.")
    qa = [("How is it different?", "Tasks are proven in Docker before they ship, not written once and trusted."),
          ("How does it solve the problem?", "Weak drafts are repaired or rejected, so only tasks that pass the official check remain."),
          ("What is our USP?", "Every task arrives with evidence: nop 0.0, oracle 1.0, planted-bug results and a cross-task matrix.")]
    y = 2.45
    for q, a in qa:
        dk.box(s, 0.6, y, 4.2, 1.25, fill=th["card"], radius=0.1)
        dk.box(s, 0.6, y, 0.07, 1.25, fill=ORANGE)
        dk.text(s, 0.85, y + 0.1, 3.8, 0.3, q, size=12.5, color=ORANGE, font=HEAD)
        dk.text(s, 0.85, y + 0.45, 3.8, 0.8, a, size=11.5, color=th["ink"], spacing=1.0)
        y += 1.4
    cols = [("", 5.1, 3.0), ("By hand", 8.1, 1.5), ("One LLM prompt", 9.6, 1.6), ("Our factory", 11.2, 1.53)]
    dk.box(s, 5.1, 2.45, 7.63, 0.45, fill=BLACK)
    for name, cx_, cw_ in cols:
        dk.text(s, cx_, 2.45, cw_, 0.45, name, size=11, color="FFFFFF" if name != "Our factory" else "FFB066", font=HEAD,
                align=PP_ALIGN.CENTER if name else PP_ALIGN.LEFT, anchor=MSO_ANCHOR.MIDDLE)
    rows = [("Repeatable from a script", "\u2717", "\u2713", "\u2713"),
            ("Run in Docker before shipping", "~", "\u2717", "\u2713"),
            ("Answer kept out of the request", "~", "\u2717", "\u2713"),
            ("Tests shown to catch planted bugs", "\u2717", "\u2717", "\u2713"),
            ("Variation between tasks measured", "~", "\u2717", "\u2713"),
            ("Evidence report for reviewers", "\u2717", "\u2717", "\u2713")]
    y = 2.9
    for i, (lab, a, b, c) in enumerate(rows):
        dk.box(s, 5.1, y, 7.63, 0.55, fill=th["card"] if i % 2 == 0 else th["bg"])
        dk.text(s, 5.25, y, 2.85, 0.55, lab, size=11, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        for (name, cx_, cw_), mark in zip(cols[1:], (a, b, c)):
            col = {"\u2713": GREEN, "~": AMBER, "\u2717": "9AA5B1"}[mark]
            dk.text(s, cx_, y, cw_, 0.55, mark, size=17, color=col, font=SYM, bold=True,
                    align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        y += 0.55
    dk.text(s, 5.1, 6.35, 7.6, 0.5, [[("\u2713 ", {"color": GREEN, "font": SYM}), ("yes    ", {}),
                                      ("~ ", {"color": AMBER, "font": SYM}), ("sometimes    ", {}),
                                      ("\u2717 ", {"color": "9AA5B1", "font": SYM}), ("rarely.   ", {}),
                                      ("Our own qualitative assessment, not a measured benchmark.", {})]],
            size=10, color=th["mut"])

    # ================================================================ 6 IDEA: features
    s, th = dk.new("Idea", key="features", tmpl="List of features offered by the solution",
                   title="A pipeline of focused stages, each removing one risk.",
                   sub="Orange stages use a model; blue ones are plain code and Docker. Difficulty and diversity are measured by the pipeline, not claimed.",
                   notes="Six stages, each answering one failure mode. The planner picks five different areas. The contract-first writer keeps tests "
                         "and solution apart. The blind reader checks the request is complete. The Harbor check packages, grades and repairs or "
                         "rejects. A weak-model difficulty jury tries each task and deepens the easy ones. The last stage plants bugs, measures "
                         "pairwise Jaccard diversity and runs the 5\u00D75 cross-check.")
    feats = [("1", "Seam planner", "Ranks Click\u2019s code by AST and PageRank and picks five separate areas to extend.",
              "Five different features, not five rewordings.", BLUE),
             ("2", "Contract-first writer", "Fixes the API and errors first. Then writes request plus tests, and the solution, in separate calls.",
              "Tests cannot be copied from the answer.", ORANGE),
             ("3", "Blind-reader check", "A fresh model reads the request and the tests and flags anything the tests need that the request never says.",
              "A fair solver can finish the task.", ORANGE),
             ("4", "Harbor check and repair", "Packages a Harbor task, runs lint, nop and oracle, then repairs from the real traceback or rejects.",
              "Nothing ships on a model\u2019s word.", ORANGE),
             ("5", "Difficulty jury and deepening", "A weak model attempts each task k=3 times; tasks it solves too easily are deepened and re-checked.",
              "Tasks are hard for the right reason.", ORANGE),
             ("6", "Planted bugs and diversity", "Breaks each solution to test the tests, measures pairwise Jaccard variation, and cross-checks all five.",
              "Proves tests are strong and tasks distinct.", BLUE)]
    for i, (num, head, what, why, col) in enumerate(feats):
        x, y = 0.6 + (i % 3) * 4.1, 2.45 + (i // 3) * 2.3
        dk.box(s, x, y, 3.9, 2.12, fill=th["card"], radius=0.12)
        dk.box(s, x, y, 3.9, 0.08, fill=col)
        dk.text(s, x + 0.22, y + 0.2, 0.5, 0.45, num, size=24, color=col, font=NUM, bold=True)
        dk.text(s, x + 0.7, y + 0.27, 3.1, 0.35, head, size=14, color=th["ink"], font=HEAD)
        dk.text(s, x + 0.22, y + 0.77, 3.5, 0.85, what, size=11, color=th["mut"], spacing=1.0)
        dk.text(s, x + 0.22, y + 1.62, 3.5, 0.4, [[("So  ", {"bold": True, "color": col, "font": HEAD}), (why, {})]],
                size=11, color=th["ink"])

    # ================================================================ 7 IDEA: process flow (swimlane)
    s, th = dk.new("Idea", key="flow", tmpl="Process flow / use-case diagram",
                   title="An engineer runs one command and reviews one report.",
                   sub="Four actors take turns. The loop in the Docker lane is where weak drafts are repaired or rejected.",
                   notes="Read it left to right. The engineer starts the run. The factory plans five slots. A model writes the request, tests "
                         "and patch. The factory packages the task and Docker runs the official check. If the score is wrong, a model repairs "
                         "from the real traceback and Docker checks again. When the score is right, planted bugs and the cross-check run, and the "
                         "engineer reviews the report. If the repair budget runs out, the task is rejected.")
    lanes = [("Engineer", "2A2F3A"), ("Factory (code)", BLUE), ("Model", ORANGE), ("Docker + Harbor", BLUE)]
    ly = [2.4, 3.26, 4.12, 4.98]
    lh = 0.8
    for (name, col), y in zip(lanes, ly):
        dk.box(s, 0.6, y, 12.13, lh, fill=th["card"], radius=0.06)
        dk.box(s, 0.6, y, 1.4, lh, fill=col, radius=0.06)
        dk.text(s, 0.6, y, 1.4, lh, name, size=11, color="FFFFFF", font=HEAD, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    colx = lambda i: 2.2 + i * 1.33          # left edge of column i
    bw, bh = 1.2, 0.56

    def node(i, lane, label, col):
        x, y = colx(i), ly[lane] + (lh - bh) / 2
        dk.box(s, x, y, bw, bh, fill=col, radius=0.08)
        dk.text(s, x + 0.05, y, bw - 0.1, bh, label, size=9.5, color="FFFFFF", font=HEAD, align=PP_ALIGN.CENTER,
                anchor=MSO_ANCHOR.MIDDLE, spacing=0.95)

    cy = lambda lane: ly[lane] + lh / 2
    cxm = lambda i: colx(i) + bw / 2
    node(0, 0, "Run one command", "2A2F3A")
    node(1, 1, "Plan five areas", BLUE)
    node(2, 2, "Write request, tests, patch", ORANGE)
    node(3, 1, "Package Harbor task", BLUE)
    node(4, 3, "Run lint, nop, oracle", BLUE)
    node(5, 2, "Repair from traceback", ORANGE)
    node(6, 3, "Jury, bugs, diversity", BLUE)
    node(7, 0, "Review the report", "2A2F3A")
    dxc, dyc = cxm(5), cy(3)
    dk.box(s, dxc - 0.62, dyc - 0.36, 1.24, 0.72, fill=GREEN, shape=MSO_SHAPE.DIAMOND)
    dk.text(s, dxc - 0.45, dyc - 0.3, 0.9, 0.6, "Scores 0.0, then 1.0?", size=8.5, color="FFFFFF", font=HEAD,
            align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, spacing=0.9)
    A = th["mut"]
    dk.arrow(s, [(colx(0) + bw, cy(0)), (cxm(1), cy(0)), (cxm(1), ly[1] + (lh - bh) / 2)], color=A)
    dk.arrow(s, [(colx(1) + bw, cy(1)), (cxm(2), cy(1)), (cxm(2), ly[2] + (lh - bh) / 2)], color=A)
    dk.arrow(s, [(colx(2) + bw, cy(2)), (cxm(3), cy(2)), (cxm(3), ly[1] + (lh + bh) / 2)], color=A)
    dk.arrow(s, [(colx(3) + bw, cy(1)), (cxm(4), cy(1)), (cxm(4), ly[3] + (lh - bh) / 2)], color=A)
    dk.arrow(s, [(colx(4) + bw, cy(3)), (dxc - 0.62, cy(3))], color=A)
    dk.arrow(s, [(dxc, dyc - 0.36), (dxc, ly[2] + (lh + bh) / 2)], color=ORANGE)
    dk.text(s, dxc + 0.1, ly[2] + 0.69, 0.5, 0.2, "no", size=9, color=ORANGE, font=HEAD)
    dk.arrow(s, [(colx(5), cy(2)), (cxm(4) + 0.12, cy(2)), (cxm(4) + 0.12, ly[3] + (lh - bh) / 2)], color=ORANGE)
    dk.arrow(s, [(dxc + 0.62, cy(3)), (colx(6), cy(3))], color=GREEN)
    dk.text(s, dxc + 0.38, cy(3) + 0.2, 0.5, 0.2, "yes", size=9, color=GREEN, font=HEAD)
    dk.arrow(s, [(colx(6) + bw, cy(3)), (cxm(7), cy(3)), (cxm(7), ly[0] + (lh + bh) / 2)], color=GREEN)
    dk.text(s, dxc - 1.0, 5.82, 2.0, 0.4, "Repair budget spent: task rejected", size=9, color=RED, font=HEAD, align=PP_ALIGN.CENTER)
    dk.box(s, 0.6, 6.25, 0.22, 0.22, fill=ORANGE, radius=0.04)
    dk.text(s, 0.9, 6.23, 2.2, 0.26, "a model writes", size=10, color=th["mut"])
    dk.box(s, 2.55, 6.25, 0.22, 0.22, fill=BLUE, radius=0.04)
    dk.text(s, 2.85, 6.23, 2.6, 0.26, "plain code or Docker", size=10, color=th["mut"])
    dk.box(s, 5.1, 6.25, 0.22, 0.22, fill="2A2F3A", radius=0.04)
    dk.text(s, 5.4, 6.23, 2.0, 0.26, "a person", size=10, color=th["mut"])
    dk.text(s, 6.6, 6.18, 6.1, 0.6, "Repeats for each task. Once oracle passes, a weak-model jury scores difficulty and deepens easy tasks, planted "
            "bugs test the tests, and Jaccard diversity plus the 5\u00D75 matrix confirm the tasks differ.", size=10, color=th["mut"], spacing=1.0)

    # ================================================================ 8 ARCHITECTURE: system
    s, th = dk.new("Architecture", key="arch", tmpl="Architecture diagram of the proposed solution",
                   title="The model only writes drafts; code and Docker do all the judging.",
                   sub="System view. Models work only in the orange zone. A draft crosses the dashed line only after code has checked it.",
                   notes="This is the system. On the left, the planner reads the repository. In the orange draft zone, the synthesizer asks "
                         "models for drafts through one cached client, and an edit checker rejects broken patches. Only checked drafts cross "
                         "the dashed line. On the right, plain code and Docker package, grade and attack every task, and write the evidence.")
    dk.box(s, 3.0, 2.38, 3.5, 4.58, fill="FFF3E6", radius=0.08)
    dk.box(s, 6.8, 2.38, 3.35, 4.58, fill="EAF3FB", radius=0.08)
    dk.text(s, 3.15, 2.42, 3.2, 0.24, "DRAFT ZONE: models write here", size=9, color=ORANGE, font=HEAD)
    dk.text(s, 6.95, 2.42, 3.1, 0.24, "JUDGE ZONE: code and Docker decide", size=9, color=BLUE, font=HEAD)
    ln = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(6.65), Inches(2.3), Inches(6.65), Inches(7.0))
    ln.line.color.rgb = rgb(ORANGE); ln.line.width = Pt(1.5); ln.line.dash_style = MSO_LINE.DASH

    def mod(x, y, w, h, name, desc, col, fill="FFFFFF"):
        dk.box(s, x, y, w, h, fill=fill, line=th["line"], radius=0.08)
        dk.box(s, x, y, 0.07, h, fill=col)
        dk.text(s, x + 0.2, y + 0.07, w - 0.3, 0.26, name, size=10.5, color=th["ink"], font=MONO, bold=True)
        dk.text(s, x + 0.2, y + 0.36, w - 0.3, h - 0.38, desc, size=9.5, color=th["mut"], spacing=0.98)

    mod(0.6, 2.7, 2.05, 0.85, "repos/click", "pinned at " + d["base_commit"][:8] + "\u2026", "2A2F3A", th["card"])
    mod(0.6, 4.05, 2.05, 1.1, "planner.py", "AST + PageRank seam map, five slots, existing-test snapshot", BLUE)
    mod(0.6, 5.65, 2.05, 1.1, "state.json  .cache/", "resumable run state; every model reply cached", "2A2F3A", th["card"])
    mod(3.2, 2.72, 3.1, 0.95, "llm.py", "one cached client; falls back across Groq, Gemini and OpenRouter", ORANGE)
    mod(3.2, 3.92, 3.1, 1.3, "synthesizer.py", "contract, then Path A (request + tests) and Path B (patch) in separate calls; blind-reader check", ORANGE)
    mod(3.2, 5.47, 3.1, 1.3, "edits.py", "anchored edits, AST guards (syntax, duplicates, light-imports rule), then git diff", BLUE)
    mod(6.95, 2.72, 3.05, 0.95, "packager.py", "Harbor 0.25 task folder, pinned Dockerfile, separate verifier", BLUE)
    mod(6.95, 3.92, 3.05, 1.3, "validator.py  jury.py", "harbor lint, nop, oracle, repair loop; weak-model difficulty jury with deepening; 5\u00D75 matrix", BLUE)
    mod(6.95, 5.47, 3.05, 1.3, "mutator.py  diversity.py  report.py", "plants bugs in Docker; measures Jaccard variation; writes summary.json, pipeline_run.json, report.html", BLUE)
    dk.box(s, 10.45, 2.72, 2.28, 0.95, fill=GREEN, radius=0.08)
    dk.text(s, 10.45, 2.72, 2.28, 0.95, ["tasks/", "five Harbor folders"], size=10.5, color="FFFFFF", font=HEAD,
            align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    dk.box(s, 10.45, 3.92, 2.28, 1.3, fill=BLACK, radius=0.08)
    dk.text(s, 10.45, 3.92, 2.28, 1.3, ["Docker + Harbor", "0.25.0", "python:3.12-slim"], size=10.5, color="FFFFFF", font=HEAD,
            align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    dk.box(s, 10.45, 5.47, 2.28, 1.3, fill=GREEN, radius=0.08)
    dk.text(s, 10.45, 5.47, 2.28, 1.3, ["evidence/", "summary.json", "pipeline_run.json", "report.html"], size=10, color="FFFFFF", font=HEAD,
            align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    A = th["mut"]
    dk.arrow(s, [(1.62, 3.55), (1.62, 4.05)], color=A)
    dk.arrow(s, [(2.65, 4.6), (3.2, 4.6)], color=A)
    dk.arrow(s, [(4.75, 3.67), (4.75, 3.92)], color=ORANGE)
    dk.arrow(s, [(4.75, 5.22), (4.75, 5.47)], color=A)
    dk.arrow(s, [(6.3, 6.12), (6.65, 6.12), (6.65, 3.2), (6.95, 3.2)], color=BLUE)
    dk.box(s, 6.12, 3.7, 1.06, 0.2, fill="FFFFFF", line=ORANGE, lw=1, radius=0.1)
    dk.text(s, 6.12, 3.7, 1.06, 0.2, "checked drafts", size=8, color=ORANGE, font=HEAD, align=PP_ALIGN.CENTER,
            anchor=MSO_ANCHOR.MIDDLE)
    dk.arrow(s, [(8.47, 3.67), (8.47, 3.92)], color=A)
    dk.arrow(s, [(8.47, 5.22), (8.47, 5.47)], color=A)
    dk.arrow(s, [(10.0, 3.2), (10.45, 3.2)], color=A)
    dk.arrow(s, [(10.0, 4.57), (10.45, 4.57)], color=A)
    dk.arrow(s, [(10.0, 6.12), (10.45, 6.12)], color=A)

    # ================================================================ 9 ARCHITECTURE: isolation
    s, th = dk.new("Architecture", key="isolation", tmpl="Architecture diagram of the proposed solution",
                   title="Tests and patch are written blind to each other.",
                   sub="Who sees what, one row per model call. The first writers work blind; repairs see only a log excerpt.",
                   notes="This is the isolation design, taken straight from the code. The test writer sees only the contract. The patch writer sees the "
                         "contract, the request and the source, but not the tests. The blind reader sees the request and tests but not the patch. "
                         "When either writer repairs after a failed run it sees only an excerpt of the Docker failure log, never the other side's file. "
                         "A traceback can include a few lines of code, so we mark those cells as log excerpt rather than claim zero visibility.")
    cols = ["Contract", "Request", "Repo code", "Reference patch", "Hidden tests"]
    gx, cw_ = 3.75, 1.78
    rowsd = [("Planner", "proposes the feature", ["W", "N", "S", "N", "N"]),
             ("Path A", "writes request + tests", ["S", "W", "N", "N", "W"]),
             ("Path B", "writes the patch", ["S", "S", "S", "W", "N"]),
             ("Blind reader", "checks the request", ["N", "S", "N", "N", "S"]),
             ("Patch repair", "after a failed run", ["S", "S", "S", "W", "E"]),
             ("Test repair", "after a failed run", ["N", "S", "N", "E", "W"]),
             ("Agent being graded", "the solver, later", ["N", "S", "S", "N", "N"])]
    dk.box(s, 0.6, 2.4, 12.13, 0.46, fill=BLACK)
    dk.text(s, 0.8, 2.4, 2.9, 0.46, "Model call", size=11, color="FFFFFF", font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
    for j, c in enumerate(cols):
        dk.text(s, gx + j * cw_, 2.4, cw_, 0.46, c, size=11, color="FFFFFF" if c not in ("Reference patch", "Hidden tests") else "FFB066",
                font=HEAD, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    pill = {"W": ("writes", ORANGE, "FFFFFF"), "S": ("sees", "DDF1E8", "137A52"), "N": ("\u2717", "ECEFF3", "9AA5B1"),
            "E": ("log excerpt", "FBEBC8", "8A5A00")}
    y = 2.86
    for i, (name, desc, cells) in enumerate(rowsd):
        dk.box(s, 0.6, y, 12.13, 0.52, fill=th["card"] if i % 2 == 0 else th["bg"])
        dk.text(s, 0.8, y + 0.04, 2.9, 0.26, name, size=11.5, color=th["ink"], font=HEAD)
        dk.text(s, 0.8, y + 0.29, 2.9, 0.2, desc, size=9, color=th["mut"])
        for j, c in enumerate(cells):
            lab, fillc, fg = pill[c]
            px = gx + j * cw_ + (cw_ - 1.15) / 2
            dk.box(s, px, y + 0.1, 1.15, 0.32, fill=fillc, radius=0.16)
            dk.text(s, px, y + 0.1, 1.15, 0.32, lab, size=10 if c != "N" else 12, color=fg, font=HEAD if c != "N" else SYM,
                    bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        y += 0.52
    dk.box(s, gx + 3 * cw_, 2.86, 2 * cw_, 3.64, fill=None, line=ORANGE, lw=1.5, radius=0.04)
    dk.text(s, 0.6, 6.62, 12.1, 0.45,
            [[("Exception by design  ", {"font": HEAD, "color": AMBER}),
              (f"If a planted bug survives, the test writer is shown that bugged diff so it can write a test that catches it. "
               f"It ran {d['strengthen_runs']} times in this run.", {})]], size=10.5, color=th["mut"], spacing=1.0)

    # ================================================================ 10 ARCHITECTURE: sandbox
    s, th = dk.new("Architecture", key="sandbox", tmpl="Architecture diagram of the proposed solution",
                   title="The solver cannot touch the grader.",
                   sub="Only the edited source code crosses from the solver\u2019s container to the grader\u2019s. The tests are restored fresh.",
                   notes="This is how grading stays honest. The solver works in one container with the repo frozen at one commit. Only its edited "
                         "source folder is handed to a separate grader container. The grader restores Click's own tests from a pinned commit, adds the "
                         "hidden feature tests, runs everything, and turns the result into one number.")
    dk.box(s, 0.6, 2.4, 5.2, 3.4, fill="FFF3E6", radius=0.1)
    dk.text(s, 0.85, 2.52, 4.7, 0.3, "SOLVER\u2019S CONTAINER (the AI agent works here)", size=10, color=ORANGE, font=HEAD)
    left = [("Click at one pinned commit", "Rebuilt as a single \u201Corphan\u201D git commit, so no history can leak anything."),
            ("Reads instruction.md", "The only task file the agent is told about."),
            ("Edits files under /app/src", "Runs as an ordinary user (uid 1000)."),
            ("Does not contain", "The reference patch or the hidden feature tests.")]
    y = 2.92
    for h_, b_ in left:
        dk.box(s, 0.85, y, 4.7, 0.64, fill="FFFFFF", line=th["line"], radius=0.06)
        dk.text(s, 1.0, y + 0.05, 4.4, 0.25, h_, size=11.5, color=th["ink"], font=HEAD)
        dk.text(s, 1.0, y + 0.32, 4.4, 0.3, b_, size=9.5, color=th["mut"])
        y += 0.7
    dk.arrow(s, [(5.85, 4.1), (7.45, 4.1)], color=BLUE, w=3)
    dk.text(s, 5.85, 3.55, 1.65, 0.5, ["only /app/src", "crosses over"], size=10, color=BLUE, font=HEAD, align=PP_ALIGN.CENTER)
    dk.box(s, 7.5, 2.4, 5.23, 3.4, fill="EAF3FB", radius=0.1)
    dk.text(s, 7.75, 2.52, 4.7, 0.3, "GRADER\u2019S CONTAINER (runs apart from the solver)", size=10, color=BLUE, font=HEAD)
    right = ["Receive the edited src/", "Restore Click\u2019s own tests from the pinned commit", "Add the hidden feature tests",
             f"Run pytest on everything ({P:,} existing + new)", "reward.py turns the results into one number"]
    y = 2.92
    for i, t in enumerate(right):
        dk.box(s, 7.75, y, 4.73, 0.46, fill="FFFFFF", line=th["line"], radius=0.06)
        dk.text(s, 7.9, y, 0.4, 0.46, str(i + 1), size=15, color=BLUE, font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 8.35, y, 4.05, 0.46, t, size=11, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        y += 0.54
    dk.text(s, 0.6, 5.98, 3, 0.25, "THE REWARD", size=10, color=ORANGE, font=HEAD)
    cases = [("Any existing test fails", "0.0", RED), ("All new tests pass", "1.0", GREEN), ("Otherwise", "share of new tests passing", AMBER)]
    for i, (lab, val, col) in enumerate(cases):
        x = 0.6 + i * 4.1
        dk.box(s, x, 6.27, 3.9, 0.7, fill=th["card"], radius=0.08)
        dk.box(s, x, 6.27, 0.07, 0.7, fill=col)
        dk.text(s, x + 0.2, 6.27, 2.0, 0.7, lab, size=11, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, x + 2.0, 6.27, 1.8, 0.7, val, size=20 if len(val) < 5 else 10.5, color=col, font=NUM if len(val) < 5 else HEAD,
                bold=True, align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)

    # ================================================================ 11 EXAMPLE
    def pretty_mut(desc):
        t = desc.split(" ", 1)[1].replace("`", "")
        return (t.replace("mutated return value to None", "return value changed to None")
                 .replace("negated if guard condition", "if guard negated")
                 .replace("flipped boolean constant", "flipped constant"))
    mut_desc = [pretty_mut(m["description"]) for m in t0["mutations"]][:2]
    s, th = dk.new("Example", key="example", tmpl="Process flow (worked example)",
                   title="One task end to end: a port-number type for Click.",
                   sub="Follow the first task from the request to its proof. Every number below comes from its real run.",
                   notes="One task, start to finish. The request asks for a new Click type that validates port numbers. There are 35 new tests and the "
                         f"reference solution adds {ex['added_lines']} lines. With nothing changed the score is 0.0. With the solution applied it is 1.0. "
                         "Then we planted six bugs and our tests caught all six, and its row in the matrix shows it passes only its own tests.")
    cards = [("1", "The request", None, "Add click.PortRange to validate TCP/UDP port numbers.", ["--port 0", "Error: Port must be", "between 1 and 65535"], BLUE),
             ("2", "The tests", f"{t0['fail_to_pass_count']}", "new tests, such as:", ["test_port_zero_raises", "test_boolean_raises", f"+ {t0['fail_to_pass_count'] - 2} more"], BLUE),
             ("3", "The solution", f"{ex['added_lines']}", "lines added in", ["types.py", "__init__.py"], BLUE),
             ("4", "Before (nop)", f"{t0['nop_reward']:.1f}", "new tests fail, existing tests still pass", [], AMBER),
             ("5", "After (oracle)", f"{t0['oracle_reward']:.1f}", f"all {t0['fail_to_pass_count']} new and {P:,} existing tests pass", [], GREEN),
             ("6", "Attack it", f"{sum(1 for m in t0['mutations'] if m['killed'])} / {len(t0['mutations'])}", "planted bugs caught, such as:",
              [mut_desc[0], mut_desc[1]], GREEN)]
    xs = [0.6 + i * 2.05 for i in range(6)]
    dk.box(s, 0.9, 2.62, 11.5, 0.03, fill=th["line"])
    for i, (num, head, big, line1, snip, col) in enumerate(cards):
        x = xs[i]
        dk.box(s, x + 0.76, 2.5, 0.28, 0.28, fill=col, shape=MSO_SHAPE.OVAL)
        dk.text(s, x + 0.76, 2.5, 0.28, 0.28, num, size=9, color="FFFFFF", font=HEAD, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        dk.box(s, x, 2.95, 1.9, 3.1, fill=th["card"], radius=0.1)
        dk.text(s, x + 0.15, 3.07, 1.65, 0.3, head, size=12.5, color=th["ink"], font=HEAD)
        yy = 3.45
        if big:
            dk.text(s, x + 0.15, yy, 1.65, 0.6, big, size=32, color=col if col != AMBER else th["ink"], font=NUM, bold=True)
            yy += 0.68
        dk.text(s, x + 0.15, yy, 1.62, 0.7, line1, size=10, color=th["mut"], spacing=1.0)
        if snip:
            dk.box(s, x + 0.12, yy + 0.72, 1.66, 0.85 if len(snip) > 2 else (1.0 if i == 5 else 0.62), fill="0B1A2B", radius=0.05)
            dk.text(s, x + 0.2, yy + 0.77, 1.55, 0.8, snip if i != 5 else [snip[0], "", snip[1]], size=8, color="E8EEF5", font=MONO, spacing=1.05)
    dk.box(s, 0.6, 6.2, 12.13, 0.7, fill=th["card"], radius=0.08)
    dk.box(s, 0.6, 6.2, 0.07, 0.7, fill=ORANGE)
    dk.text(s, 0.85, 6.2, 3.6, 0.7, ["Its row in the cross-check", "this solution against all five tasks\u2019 tests"], size=10.5,
            color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
    for j, v in enumerate(d["matrix"][0]):
        mx = 5.0 + j * 0.78
        dk.box(s, mx, 6.3, 0.66, 0.5, fill=GREEN if v >= 1 else "ECEFF3", radius=0.08)
        dk.text(s, mx, 6.3, 0.66, 0.5, f"{v:.1f}", size=12, color="FFFFFF" if v >= 1 else th["mut"], font=HEAD,
                align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    dk.text(s, 9.1, 6.2, 3.55, 0.7, "It passes only its own tests (first column), so the tasks are distinct.",
            size=10.5, color=th["mut"], anchor=MSO_ANCHOR.MIDDLE)

    # ================================================================ 12 INTERFACE
    s, th = dk.new("Example", key="interface", tmpl="Wireframes / mock diagrams",
                   title="Two surfaces: a command line to run it, a report to review it.",
                   sub="There is no web app to set up. An engineer types a command, then opens one HTML file.",
                   notes="This is the interface. The command line has one command per stage, plus run-all for the whole pipeline. "
                         "The report is a single HTML page that shows every task, every gate and the full matrix. Both are real, not mock-ups.")
    dk.box(s, 0.6, 2.4, 5.7, 4.0, fill="0B1A2B", radius=0.1)
    for i, c in enumerate(["FF5F57", "FEBC2E", "28C840"]):
        dk.box(s, 0.8 + i * 0.22, 2.55, 0.14, 0.14, fill=c, shape=MSO_SHAPE.OVAL)
    dk.text(s, 0.85, 2.9, 5.3, 3.4, [
        [("$ python -m task_factory.cli --help", {"color": "7FC4FF"})],
        [("", {})],
        [("plan      ", {"color": "FFB066"}), ("Seam map, 2,434-test baseline, five slots", {})],
        [("generate  ", {"color": "FFB066"}), ("Write request, tests, patch; package", {})],
        [("validate  ", {"color": "FFB066"}), ("lint, nop = 0.0, oracle = 1.0, repair", {})],
        [("mutate    ", {"color": "FFB066"}), ("Plant bugs; add tests for any miss", {})],
        [("matrix    ", {"color": "FFB066"}), ("Every patch against every task\u2019s tests", {})],
        [("report    ", {"color": "FFB066"}), ("Write summary.json and report.html", {})],
        [("run-all   ", {"color": "FFB066"}), ("The whole pipeline, resumable", {})],
    ], size=10.5, color="E8EEF5", font=MONO, spacing=1.35)
    dk.text(s, 0.6, 6.5, 5.7, 0.3, "Surface 1: the command line (task_factory.cli)", size=11, color=th["mut"], font=HEAD)
    dk.box(s, 6.6, 2.4, 6.13, 0.34, fill="DCE2EA", radius=0.06)
    dk.text(s, 6.8, 2.4, 5.8, 0.34, "evidence/report.html", size=9.5, color="5B6675", font=MONO, anchor=MSO_ANCHOR.MIDDLE)
    shot = ASSETS / "report.png"
    if shot.exists():
        s.shapes.add_picture(str(shot), Inches(6.6), Inches(2.74), width=Inches(6.13), height=Inches(3.66))
    dk.text(s, 6.6, 6.5, 6.1, 0.3, "Surface 2: the evidence report, opened in any browser", size=11, color=th["mut"], font=HEAD)

    # ================================================================ 13 DEMO
    s, th = dk.new("Demo", key="demo", dark=True, tmpl="Walkthrough demo (required deliverable)",
                   title="See the whole pipeline run, from repo to graded tasks.",
                   sub="Real Docker and real Harbor. Watch for the same task scoring 0.0 untouched and 1.0 with the solution.",
                   notes="Play the video here. If it does not play, run the commands from the demo script live. Pause on the two scores: "
                         "0.0 before the fix, 1.0 after.")
    vx, vy, vw, vh = 0.6, 2.4, 7.6, 4.275
    poster = make_poster(ASSETS / "poster.png")
    if args.video and Path(args.video).exists():
        s.shapes.add_movie(str(args.video), Inches(vx), Inches(vy), Inches(vw), Inches(vh),
                           poster_frame_image=str(poster), mime_type="video/mp4")
    else:
        s.shapes.add_picture(str(poster), Inches(vx), Inches(vy), Inches(vw), Inches(vh))
    dk.text(s, 8.65, 2.4, 4, 0.3, "WHAT YOU WILL SEE", size=10, color=ORANGE, font=HEAD)
    chapters = [("0:00", "Start from the pinned Click release"), ("0:40", "Plan five different features"),
                ("1:25", "Open one finished task folder"), ("2:20", "Grade it live: nop 0.0, oracle 1.0"),
                ("3:15", "Attack it: planted bugs, matrix, report")]
    _cj = Path(__file__).with_name("video") / "chapters_t1.json"
    if args.video and _cj.exists():
        chapters = [tuple(c) for c in json.loads(_cj.read_text(encoding="utf-8"))]
    y = 2.78
    for ts, label in chapters:
        dk.box(s, 8.65, y, 4.08, 0.7, fill=th["card"], radius=0.1)
        dk.text(s, 8.85, y, 0.8, 0.7, ts, size=13, color=th["accent"], font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 9.6, y, 3.05, 0.7, label, size=11.5, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        y += 0.78

    # ================================================================ 14 RESULTS: validity
    s, th = dk.new("Results", key="validity", tmpl="Validation evidence",
                   title=f"All {n} tasks pass the official check: 0.0 before, 1.0 after.",
                   sub="Before fix is a nop run (change nothing). After fix is an oracle run (apply our solution). Both ran in Docker with Harbor 0.25.",
                   notes="The headline result. All five tasks score 0.0 untouched and 1.0 with the solution, and each run re-checks "
                         "2,434 existing tests. The table also shows an honest column: the blind-reader check still has open notes on three tasks.")
    big = [(f"{d['validated']} / {n}", "tasks with clean lint, nop and oracle", th["accent"]),
           ("0.0", "score before the fix, every task", th["accent"]),
           ("1.0", "score after the fix, every task", GREEN),
           (f"{P:,}", "existing tests re-run for each task", th["accent"])]
    for i, (b, l, c) in enumerate(big):
        stat(dk, s, th, 0.6 + i * 3.05, 2.4, 2.9, b, l, size=40, color=c)
    tcols = [("Task", 0.6, 3.1), ("New tests", 3.8, 1.2), ("Before fix", 5.0, 1.2), ("After fix", 6.2, 1.2),
             ("Bugs caught", 7.4, 1.5), ("Request check", 8.9, 1.6), ("Code changed", 10.5, 2.2)]
    dk.box(s, 0.6, 4.1, 12.13, 0.4, fill=BLACK)
    for name, cx_, cw2 in tcols:
        dk.text(s, cx_ + 0.12, 4.1, cw2, 0.4, name, size=10.5, color="FFFFFF", font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
    y = 4.5
    for i, t in enumerate(tasks):
        dk.box(s, 0.6, y, 12.13, 0.46, fill=th["card"] if i % 2 == 0 else th["bg"])
        killed = sum(1 for m in t["mutations"] if m["killed"])
        vals = [short(t["slug"]), str(t["fail_to_pass_count"]), f"{t['nop_reward']:.1f}", f"{t['oracle_reward']:.1f}",
                f"{killed} of {len(t['mutations'])}", "clear" if t["blind_audit_passed"] else "gaps noted",
                ", ".join(os.path.basename(f) for f in t["target_files"])]
        for (name, cx_, cw2), v in zip(tcols, vals):
            c = th["ink"]
            if name == "After fix":
                c = GREEN
            if name == "Request check":
                c = GREEN if v == "clear" else AMBER
            dk.text(s, cx_ + 0.12, y, cw2, 0.46, v, size=10.5, color=c, font=MONO if name in ("Task", "Code changed") else BODY,
                    bold=name in ("After fix", "Request check"), anchor=MSO_ANCHOR.MIDDLE)
        y += 0.46
    dk.text(s, 0.6, 6.85, 12, 0.22, "Source: evidence/summary.json and the Harbor trial logs in evidence/harbor_jobs/.", size=9, color=th["mut"])

    # ================================================================ 15 RESULTS: mutation
    s, th = dk.new("Results", key="mutation", tmpl="Validation evidence (mutation testing)",
                   title=f"Our tests catch {d['mut_killed']} of {d['mut_total']} planted bugs.",
                   sub="A mutant is a small bug we plant in the solution. A strong test suite should fail on every one.",
                   notes="Passing the official check shows the tests accept a right answer. This shows they reject wrong ones. We planted six small bugs "
                         "in each solution and the tests caught 28 of 30. We show the two they missed, and the plan is to add tests that catch them.")
    stat(dk, s, th, 0.6, 2.4, 4.2, f"{d['mut_mean']*100:.1f}%", "of planted bugs caught on average (gate: 80%)", size=58, color=th["accent"])
    stat(dk, s, th, 0.6, 4.05, 4.2, f"{d['mut_killed']} of {d['mut_total']}", "caught, six planted per task", size=38, color=th["ink"])
    dk.chip(s, 0.6, 5.55, "mutant", "a planted bug, such as flipping > to >=", 4.3, th)
    dk.chip(s, 0.6, 6.05, "caught", "the new tests fail on it", 4.3, th)
    dk.text(s, 5.3, 2.4, 7, 0.3, "Bugs caught per task", size=12.5, color=th["ink"], font=HEAD)
    y = 2.82
    for t in tasks:
        k = sum(1 for m in t["mutations"] if m["killed"])
        r = k / len(t["mutations"])
        dk.text(s, 5.3, y + 0.05, 2.4, 0.3, short(t["slug"]), size=10.5, color=th["mut"], font=MONO)
        dk.box(s, 7.8, y, 4.0, 0.34, fill=th["card"], radius=0.05)
        dk.box(s, 7.8, y, 4.0 * r, 0.34, fill=GREEN if r == 1 else AMBER, radius=0.05)
        dk.box(s, 7.8 + 4.0 * 0.8, y - 0.05, 0.02, 0.44, fill=th["ink"])
        dk.text(s, 11.9, y + 0.02, 0.85, 0.3, f"{k} of {len(t['mutations'])}", size=11.5, color=th["ink"], font=NUM, bold=True,
                align=PP_ALIGN.RIGHT)
        y += 0.5
    dk.text(s, 7.8 + 4.0 * 0.8 - 0.5, 5.32, 1.0, 0.2, "80% gate", size=9, color=th["mut"], align=PP_ALIGN.CENTER)
    y = 5.6
    for slug, m in d["survivors"][:2]:
        dk.box(s, 5.3, y, 7.43, 0.5, fill=th["card"], radius=0.08)
        dk.box(s, 5.3, y, 0.07, 0.5, fill=AMBER)
        dk.text(s, 5.55, y, 7.1, 0.5, [[("Missed  ", {"font": HEAD, "color": AMBER, "bold": True}),
                                         (f"{short(slug)}  \u00B7  {m['description'].replace('src/click/', '')}", {"font": MONO, "size": 9.5})]],
                size=10, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE)
        y += 0.58
    dk.text(s, 5.3, 6.78, 7.4, 0.25, "Next: add one test for each missed bug.", size=10, color=th["mut"])

    # ================================================================ 16 RESULTS: variation
    areas = {"slot_1_param_type": "Parameter types", "slot_2_option_policy": "Option rules", "slot_3_command_lifecycle": "Command groups",
             "slot_4_help_formatting": "Help output", "slot_5_testing_runner": "Test runner"}
    s, th = dk.new("Results", key="variation", tmpl="Validation evidence (task variation)",
                   title="The five tasks are genuinely different from each other.",
                   sub="Each changes a different part of Click, and each reference solution passes only its own tests.",
                   notes="Meaningful variation, measured. On the left, five tasks that touch five different parts of Click. On the right, the cross-check: "
                         "every solution run against every task's tests. A 1.0 only on the diagonal means no solution accidentally solves another task.")
    dk.text(s, 0.6, 2.4, 6, 0.3, "FIVE TASKS, FIVE AREAS OF CLICK", size=10, color=ORANGE, font=HEAD)
    y = 2.78
    for i, t in enumerate(tasks):
        dk.box(s, 0.6, y, 6.2, 0.74, fill=th["card"], radius=0.08)
        dk.text(s, 0.8, y, 0.4, 0.74, str(i + 1), size=20, color=BLUE, font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 1.25, y + 0.1, 3.7, 0.3, t["public_symbols"][0], size=11.5, color=th["ink"], font=MONO, bold=True)
        dk.text(s, 1.25, y + 0.4, 3.7, 0.28, areas.get(t["slot_id"], t["archetype"]), size=10, color=th["mut"])
        dk.text(s, 5.0, y, 1.6, 0.74, [[(str(t["fail_to_pass_count"]), {"font": NUM, "bold": True, "size": 18, "color": th["ink"]}),
                                        ("  new tests", {"size": 9.5, "color": th["mut"]})]], align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
        y += 0.82
    gx, gy, cell = 8.0, 3.0, 0.62
    dk.text(s, gx, 2.4, 4.7, 0.3, "EVERY SOLUTION AGAINST EVERY TASK\u2019S TESTS", size=10, color=ORANGE, font=HEAD)
    for j in range(n):
        dk.text(s, gx + 0.55 + j * cell, 2.72, cell, 0.25, f"T{j+1}", size=10, color=th["mut"], font=HEAD, align=PP_ALIGN.CENTER)
    for i in range(n):
        dk.text(s, gx, gy + i * cell, 0.55, cell, f"S{i+1}", size=10, color=th["mut"], font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
        for j in range(n):
            v = d["matrix"][i][j]
            dk.box(s, gx + 0.55 + j * cell + 0.03, gy + i * cell + 0.03, cell - 0.06, cell - 0.06,
                   fill=GREEN if v == 1.0 else th["card"], radius=0.06)
            dk.text(s, gx + 0.55 + j * cell, gy + i * cell, cell, cell, f"{v:.1f}", size=12.5,
                    color="FFFFFF" if v == 1.0 else th["mut"], font=NUM, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    dk.text(s, gx, 6.2, 4.75, 0.7,
            [[("How to read it  ", {"font": HEAD, "color": ORANGE}),
              ("Row S3 is the solution to task 3. A 1.0 under T3 means it passes task 3\u2019s tests. A 0.0 elsewhere means it does not solve another task.", {})]],
            size=10.5, color=th["ink"], spacing=1.0)
    dk.text(s, 6.95, 6.2, 0.9, 0.3, "25 / 25" if d["matrix_clean"] else "check", size=15, color=GREEN, font=NUM, bold=True)
    dk.text(s, 6.95, 6.52, 0.9, 0.4, "as designed", size=9.5, color=th["mut"])

    # ================================================================ 17 TECHNOLOGIES
    s, th = dk.new("Stack & cost", key="tech", tmpl="Technologies to be used in the solution",
                   title="Built on open tools, with every model and idea declared.",
                   sub="Four layers, listed in full as the guide requires. Built and verified in the Cursor IDE.",
                   notes="Everything we used, in four layers: the pipeline code, the containers and graders, the four models, and the three "
                         "ideas we reused from other projects. This is also written out in the technical report.")
    layers = [("Pipeline", BLUE, ["Python 3.12", "typer (command line)", "pydantic (schemas)", "openai SDK (any compatible endpoint)", "python-dotenv", "git (patches, orphan commit)"]),
              ("Containers and grading", BLUE, ["Docker Desktop", "python:3.12-slim, pinned by digest", "Harbor 0.25.0", "pytest 8.4.1", "harbor lint, run -a nop, -a oracle"]),
              ("Models (4, via cached client)", ORANGE, [f"{k}  \u00B7  {v} calls" for k, v in d["by_model"].most_common()]),
              ("Ideas we reused", GREEN, ["Aider repo-map: AST + PageRank to rank code", "CodeKiln: structured patch validation, so anchored edits", "SWE-bench: fail-to-pass and pass-to-pass test lists"])]
    for i, (head, col, items) in enumerate(layers):
        x = 0.6 + i * 3.08
        dk.box(s, x, 2.45, 2.9, 4.4, fill=th["card"], radius=0.12)
        dk.box(s, x, 2.45, 2.9, 0.08, fill=col)
        dk.text(s, x + 0.2, 2.65, 2.55, 0.5, head, size=13.5, color=th["ink"], font=HEAD, spacing=0.95)
        y = 3.3
        for it in items:
            dk.box(s, x + 0.2, y + 0.07, 0.08, 0.08, fill=col, shape=MSO_SHAPE.OVAL)
            dk.text(s, x + 0.4, y, 2.35, 0.55, it, size=10.5, color=th["ink"], spacing=1.0)
            y += 0.55 if len(it) > 30 else 0.42

    # ================================================================ 18 COST
    s, th = dk.new("Stack & cost", key="cost", tmpl="Estimated implementation cost",
                   title=f"It costs almost nothing to run: {d['llm_calls']} model calls for five tasks.",
                   sub="Free-tier model endpoints, a reply cache and local Docker keep the bill near zero.",
                   notes="Cost is small. The whole five-task run, including every repair, took 52 model calls on free-tier endpoints. Replies are "
                         "cached so a rerun does not call the models again. Docker runs locally. The timings are from the Harbor logs.")
    tiles = [(f"{d['llm_calls']}", "model calls", "for the whole run, repairs included", th["accent"]),
             ("~$0", "model spend", "free-tier endpoints; the cache makes reruns free", GREEN),
             (f"{d['trial_median']:.0f} s", "typical Harbor run", f"median of {len(d['trial_secs'])} logged runs", th["accent"]),
             (f"{d['trial_total_min']:.0f} min", "total Docker time", f"{d['nop_runs']} nop + {d['oracle_runs']} oracle runs", th["accent"])]
    for i, (b, l, sub_, c) in enumerate(tiles):
        x = 0.6 + i * 3.08
        dk.box(s, x, 2.4, 2.9, 1.95, fill=th["card"], radius=0.12)
        dk.text(s, x + 0.22, 2.5, 2.5, 0.8, b, size=38, color=c, font=NUM, bold=True)
        dk.text(s, x + 0.22, 3.3, 2.5, 0.3, l, size=13, color=th["ink"], font=HEAD)
        dk.text(s, x + 0.22, 3.62, 2.5, 0.7, sub_, size=10.5, color=th["mut"], spacing=1.0)
    dk.text(s, 0.6, 4.62, 6, 0.3, "WHAT THE MODEL CALLS WERE FOR", size=10, color=ORANGE, font=HEAD)
    purp = d["by_purpose"].most_common()
    y = 4.98
    for name, v in purp[:5]:
        dk.text(s, 0.6, y, 2.6, 0.3, name, size=10.5, color=th["mut"])
        dk.box(s, 3.2, y + 0.02, 5.2, 0.26, fill=th["card"], radius=0.05)
        dk.box(s, 3.2, y + 0.02, max(0.08, 5.2 * v / max(c for _, c in purp)), 0.26, fill=ORANGE, radius=0.05)
        dk.text(s, 8.5, y, 0.6, 0.3, str(v), size=11, color=th["ink"], font=NUM, bold=True)
        y += 0.37
    dk.box(s, 9.5, 4.62, 3.23, 2.2, fill=th["card"], radius=0.12)
    dk.text(s, 9.72, 4.75, 2.8, 0.3, "WHAT YOU NEED TO RUN IT", size=10, color=ORANGE, font=HEAD)
    dk.text(s, 9.72, 5.1, 2.85, 1.7, ["Docker Desktop", "Python 3.12", "Harbor 0.25.x", "A free-tier API key"], size=11, color=th["ink"], spacing=1.3)

    # ================================================================ 19 LIMITS + NEXT
    flagged = ", ".join(short(t["slug"]) for t in d["audit_flagged"])
    s, th = dk.new("Next steps", key="limits", tmpl="Honest limitations and plan",
                   title="What is not done yet, and what we do next.",
                   sub="We would rather you hear these gaps from us.",
                   notes="Four gaps, stated plainly. Three tasks still have open notes from the blind-reader check. Two planted bugs slip past the tests. "
                         "Difficulty is measured on one of the five tasks so far (2 of 3 solved); the other four are not measured, because the juror model hit rate limits or returned invalid JSON. Diversity is measured (max similarity 0.05). "
                         "And so far it is one repository. The plan on the right fixes them in order.")
    dk.text(s, 0.6, 2.35, 5.8, 0.3, "KNOWN GAPS", size=10, color=RED, font=HEAD)
    gaps = [(f"{len(d['audit_flagged'])} of {n}", f"tasks have open blind-reader notes ({flagged}), so the request can be clearer."),
            (f"{len(d['survivors'])}", "planted bugs slip past the tests, so two tests need strengthening."),
            ("1 of 5", "tasks have a measured difficulty number so far; the other four were not measured (juror rate limits and invalid JSON)."),
            ("1", "repository so far (Click); the five slots are still written for Click.")]
    y = 2.7
    for b, t_ in gaps:
        dk.box(s, 0.6, y, 5.9, 0.9, fill=th["card"], radius=0.1)
        dk.text(s, 0.8, y, 1.4, 0.9, b, size=22, color=RED, font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 2.25, y, 4.15, 0.9, t_, size=11, color=th["ink"], anchor=MSO_ANCHOR.MIDDLE, spacing=1.0)
        y += 1.0
    dk.text(s, 6.9, 2.35, 5.8, 0.3, "NEXT, IN ORDER", size=10, color=GREEN, font=HEAD)
    nxt = [("1", "Close the request notes", "Add the missing lines the blind reader asked for, then re-run nop and oracle."),
           ("2", "Catch the two missed bugs", "Add a test for each; aim for every planted bug caught."),
           ("3", "Measure difficulty on the other four", "Use a juror that returns valid JSON inside the rate limit, then publish the solve rates."),
           ("4", "Add a second repository", "Make the slot planner read its slots from data, and try zod or jsoncpp.")]
    y = 2.7
    for b, h_, t_ in nxt:
        dk.box(s, 6.9, y, 5.83, 0.9, fill=th["card"], radius=0.1)
        dk.text(s, 7.1, y, 0.5, 0.9, b, size=22, color=GREEN, font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 7.65, y + 0.1, 4.9, 0.3, h_, size=12.5, color=th["ink"], font=HEAD)
        dk.text(s, 7.65, y + 0.42, 4.95, 0.5, t_, size=10, color=th["mut"], spacing=1.0)
        y += 1.0

    # ================================================================ 20 DELIVERABLES
    s, th = dk.new("Next steps", key="deliver", tmpl="Requirements of the hackathon (deliverables)",
                   title="Everything the guide asks for is in the repo.",
                   sub="The five required deliverables, and where to find the evidence for each judging criterion.",
                   notes="The five deliverables the guide asks for, each with its location. At the bottom, the three judging criteria and the slides "
                         "that answer each one.")
    dl = [("Runnable source code", "src/task_factory/, tests/unit/, pyproject.toml"),
          ("Sample outputs", f"runs/click_8_5_1/tasks/: {n} Harbor 0.25 packages at {d['base_commit'][:8]}"),
          ("Validation evidence", "evidence/summary.json, pipeline_run.json, report.html, harbor_jobs/ logs"),
          ("Technical explanation", "docs/TECHNICAL_REPORT.md: design, assumptions, reused parts, models"),
          ("Walkthrough demo", "docs/DEMO_SCRIPT.md: the script; the recorded video is attached with the submission")]
    y = 2.35
    for h_, t_ in dl:
        dk.box(s, 0.6, y, 7.2, 0.7, fill=th["card"], radius=0.1)
        dk.box(s, 0.78, y + 0.18, 0.34, 0.34, fill=GREEN, shape=MSO_SHAPE.OVAL)
        dk.text(s, 0.78, y + 0.18, 0.34, 0.34, "\u2713", size=12, color="FFFFFF", font=SYM, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        dk.text(s, 1.3, y + 0.07, 6.4, 0.3, h_, size=12.5, color=th["ink"], font=HEAD)
        dk.text(s, 1.3, y + 0.37, 6.4, 0.3, t_, size=9.5, color=th["mut"])
        y += 0.78
    dk.text(s, 8.2, 2.35, 4.5, 0.3, "REPRODUCE", size=10, color=ORANGE, font=HEAD)
    dk.box(s, 8.2, 2.68, 4.53, 1.55, fill="0B1A2B", radius=0.1)
    dk.text(s, 8.4, 2.78, 4.2, 1.4, ["pip install -e .", "python -m task_factory.cli run-all", "harbor run -p <task> -a nop", "harbor run -p <task> -a oracle"],
            size=10.5, color="E8EEF5", font=MONO, spacing=1.3)
    dk.text(s, 8.2, 4.4, 4.5, 0.3, "MODELS DECLARED", size=10, color=ORANGE, font=HEAD)
    dk.text(s, 8.2, 4.72, 4.5, 1.2, [m for m in d["models"]], size=9.5, color=th["ink"], font=MONO, spacing=1.2)
    crit = [("Implementation and repeatability", ["flow", "interface", "deliver"]),
            ("Validity and validation evidence", ["validity", "mutation"]),
            ("Task quality and novelty", ["usp", "variation", "example"])]
    for i, (name, keys) in enumerate(crit):
        x = 0.6 + i * 4.1
        dk.box(s, x, 6.35, 3.9, 0.62, fill=th["card"], line=th["line"], radius=0.08)
        dk.text(s, x + 0.18, 6.35, 3.6, 0.62,
                [[(name, {"font": HEAD, "size": 10.5})],
                 [("See slides " + ", ".join(str(dk.num[k]) for k in keys), {"size": 9.5, "color": th["mut"]})]],
                color=th["ink"], anchor=MSO_ANCHOR.MIDDLE, spacing=0.95)

    # ================================================================ 21 THANK YOU (organiser artwork)
    ty = dk.prs.slides.add_slide(dk.blank)
    ty.shapes.add_picture(str(ASSETS / "bg_end.png"), 0, 0, width=dk.prs.slide_width, height=dk.prs.slide_height)
    ty.notes_slide.notes_text_frame.text = "Thank you. Questions are welcome."
    dk.num["thanks"] = len(dk.prs.slides)

    # ---- trackers (need final counts)
    counts = Counter(sec for _, sec, _, _ in dk.trackers)
    for s_, sec, th_, ty_ in dk.trackers:
        dk.tracker(s_, sec, th_, ty_, counts)

    out = ROOT / "ppt" / "Track1_Deck.pptx"
    dk.prs.save(out)
    print("saved", out, "slides:", len(dk.prs.slides))
    return out


def make_poster(path: Path, title: str = "Demo walkthrough",
                sub: str = "nop 0.0  \u2192  oracle 1.0  \u00B7  about 4 minutes") -> Path:
    """Placeholder poster frame for the demo video."""
    w, h = 1600, 900
    im = Image.new("RGB", (w, h), (8, 16, 28))
    dr = ImageDraw.Draw(im)
    for x in range(0, w, 40):
        dr.line([(x, 0), (x, h)], fill=(14, 26, 42))
    for y in range(0, h, 40):
        dr.line([(0, y), (w, y)], fill=(14, 26, 42))
    cx, cy, r = w // 2, h // 2 - 40, 110
    dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(216, 130, 55))
    dr.polygon([(cx - 36, cy - 62), (cx - 36, cy + 62), (cx + 66, cy)], fill=(11, 26, 43))
    try:
        f1 = ImageFont.truetype("segoeuib.ttf", 54)
        f2 = ImageFont.truetype("segoeui.ttf", 32)
    except Exception:
        f1 = f2 = ImageFont.load_default()
    for txt, f, yy, col in [(title, f1, cy + 150, (255, 255, 255)),
                            (sub, f2, cy + 225, (159, 176, 195))]:
        tw = dr.textlength(txt, font=f)
        dr.text(((w - tw) / 2, yy), txt, font=f, fill=col)
    im.save(path)
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", default="[Team name]")
    ap.add_argument("--leader", default="[Team leader]")
    ap.add_argument("--video", default=None, help="path to demo .mp4 to embed on the demo slide")
    build(ap.parse_args())
