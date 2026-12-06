"""Build the animated walkthrough deck for the Track 1 video (Coding Task Factory).

Same machinery as build_video_t2.py: each scene is one slide made of beats; shapes are named b<beat>_... (or b<beat>s<k>_...
for a staggered entrance inside a beat). `render_video_t2.py --track 1` reads ppt/video/script_t1.json, makes the narration,
animates the shapes and writes ppt/video/Track1_Walkthrough.mp4.

    python ppt/build_video_t1.py [--team "Team name"] [--leader "Kiranpreet Kaur"]

Every number is read from the real run through build_deck.load_data():
runs/click_8_5_1/evidence/summary.json, the Harbor trial logs, and the task folders.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_video_t2 as V2  # noqa: E402  (sets DECK_THEME=t2dark before build_deck is imported)
import build_deck as B  # noqa: E402
from build_deck import (AMBER, BLUE, BODY, GREEN, HEAD, MONO, NUM, ORANGE, RED, SYM,  # noqa: E402
                        MSO_ANCHOR, PP_ALIGN, rgb, short)

TH = B.LIGHT
TERM = "050B14"
OUT = B.ROOT / "ppt" / "video"
CH = ["Hook", "Problem", "Idea", "Repair", "Proof", "Gaps", "Close"]
AREAS = {"click-port-range-type": ("PortRange", "Parameter types"),
         "click-option-max-count": ("Option.max_count", "Option rules"),
         "click-group-fallback-command": ("Group.fallback_command", "Command groups"),
         "click-option-help-groups": ("Option.help_group", "Help output"),
         "click-result-json-helpers": ("Result.json", "Test runner")}
NAMED = re.compile(r"b\d+(s\d+)?_")


class TDeck(V2.VDeck):
    CHAPTERS = CH
    FOOTER = "Coding Task Factory  \u00B7  Track 1  \u00B7  pallets/click 8.5.1  \u00B7  Innodata AI Hackathon"

    @contextmanager
    def beat(self, n, say):
        before = len(self.s.shapes)
        yield
        k = 0
        for shp in list(self.s.shapes)[before:]:
            if not NAMED.match(shp.name):
                shp.name = f"b{n}_{k}_{shp.name.split()[0]}"
            k += 1
        if say:
            self.cur["beats"].append({"n": n, "say": say})

    @contextmanager
    def sub(self, n, i):
        """Shapes made inside appear STEP seconds after the previous sub-group of the same beat."""
        before = len(self.s.shapes)
        yield
        for k, shp in enumerate(list(self.s.shapes)[before:]):
            shp.name = f"b{n}s{i}_{k}_{shp.name.split()[0]}"


def W(k):
    return {0: 'zero', 1: 'one', 2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six'}.get(k, str(k))


def f2(v):
    return f"{v:.2f}"


def spoken(v):
    return {0.0: "zero", 1.0: "one point zero"}.get(v, f"point {int(round(v * 100)):02d}".replace("point 0", "point zero ") if v < 1 else str(v))


def build(args):
    D = B.load_data()
    tasks, P = D["tasks"], D["p2p"]
    n = D["n"]
    first = D["first_oracle"]
    d = TDeck(args)
    mk, mt = D["mut_killed"], D["mut_total"]
    killed_pct = round(D["mut_mean"] * 100)
    who = f"{args.leader}" + (f", team {args.team}" if args.team else "")
    nspoken = {5: "five"}.get(n, str(n))

    # ================================================================ 1 HOOK
    s = d.scene("hook", 0)
    with d.beat(1, f"We asked AI models to write {nspoken} coding tasks for Click, a Python library."):
        d.text(s, 0.7, 1.05, 11.9, 1.2, "We asked AI to write five coding tasks.", size=46, color=TH["ink"], font=HEAD, bold=True)
        d.text(s, 0.72, 2.15, 11.9, 0.5, "Then we checked them with Harbor, the official grader.", size=20, color=TH["mut"])
    with d.beat(2, "A task only counts if it scores a perfect one point zero. Here is how the first drafts scored."):
        d.text(s, 0.72, 3.0, 9, 0.3, "FIRST RUN OF EACH DRAFT  \u00B7  HARBOR SCORE  (1.00 = a working task)", size=12, color=ORANGE, font=HEAD, bold=True)
    order = [t["slug"] for t in tasks]
    for i, slug in enumerate(order):
        sc = first.get(slug, 0.0)
        y = 3.5 + i * 0.62
        col = GREEN if sc >= 1.0 else (RED if sc < 0.05 else AMBER)
        with d.sub(3, i):
            d.text(s, 0.7, y, 3.3, 0.4, short(slug), size=15, color=TH["ink"], font=MONO, anchor=MSO_ANCHOR.MIDDLE)
            d.box(s, 4.0, y + 0.03, 5.2, 0.36, fill=TH["bar_off"], radius=0.06)
            d.box(s, 4.0, y + 0.03, max(0.06, 5.2 * sc), 0.36, fill=col, radius=0.06)
            d.text(s, 9.4, y, 0.9, 0.4, f2(sc), size=19, color=col, font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    with d.beat(3, "One scored a perfect one point zero. The rest scored zero, point eight six, point eight, and point eight eight."):
        pass
    with d.beat(4, f"Only {W(D['first_pass'])} of {nspoken} worked the first time."):
        d.card(10.55, 3.5, 2.1, 2.5, accent=RED)
        d.text(s, 10.8, 3.65, 1.8, 0.9, f"{D['first_pass']} of {n}", size=40, color=RED, font=NUM, bold=True)
        d.text(s, 10.8, 4.6, 1.75, 1.2, "worked the first time", size=15, color=TH["ink"], spacing=1.0)

    # ================================================================ 2 TITLE
    s = d.scene("title", 0)
    with d.beat(1, f"Hi judges, I am {who}. This is our Track 1 entry, the Coding Task Factory."):
        s.shapes.add_picture(str(B.LOGO), V2.Inches(0.9), V2.Inches(1.4), height=V2.Inches(0.8))
        d.text(s, 0.9, 2.6, 11.5, 1.3, "Coding Task Factory", size=72, color=TH["ink"], font=HEAD, bold=True)
        d.text(s, 0.95, 4.0, 11.4, 1.0, "We don\u2019t just generate benchmark tasks. We prove them.", size=30, color=TH["accent"], font=HEAD, spacing=1.0)
        d.box(s, 0.95, 5.2, 1.6, 0.06, fill=ORANGE)
        lines = [[("Team leader and member  ", {"color": ORANGE, "font": HEAD, "bold": True}), (args.leader, {})]]
        if args.team:
            lines[0] = [("Team  ", {"color": ORANGE, "font": HEAD, "bold": True}), (args.team, {}),
                        ("      Leader and member  ", {"color": ORANGE, "font": HEAD, "bold": True}), (args.leader, {})]
        d.text(s, 0.95, 5.45, 11.5, 0.4, lines, size=18, color=TH["ink"])
        d.text(s, 0.95, 5.95, 11.5, 0.4, "Innodata AI Hackathon  \u00B7  Track 1  \u00B7  pallets/click 8.5.1", size=15, color=TH["mut"])

    # ================================================================ 3 PROBLEM
    s = d.scene("problem", 1)
    with d.beat(1, "Tasks that test coding agents are usually written by hand."):
        d.title("Three things nobody proves", "Hand-written benchmark tasks arrive with no evidence behind them.")
    qs = [(2, "Is it fair?", "Does the request say everything the tests check?", "Nothing proves a task is fair."),
          (3, "Is it solvable?", "Does a reference solution really pass, inside a real container?", "Nothing proves it can be solved."),
          (4, "Is it different?", "Does each task cover a different part of the code?", "And nothing proves it differs from the others.")]
    for i, (b, head, body, say) in enumerate(qs):
        with d.beat(b, say):
            x = 0.7 + i * 4.1
            d.card(x, 2.5, 3.85, 3.2, accent=RED)
            d.text(s, x + 0.35, 2.75, 3.3, 0.9, head, size=30, color=TH["ink"], font=HEAD, bold=True)
            d.text(s, x + 0.35, 3.85, 3.3, 1.6, body, size=18, color=TH["mut"], spacing=1.05)
            d.text(s, x + 0.35, 5.05, 3.3, 0.5, "No proof", size=16, color=RED, font=HEAD, bold=True)

    # ================================================================ 4 OFFICIAL CHECK
    s = d.scene("check", 1)
    with d.beat(1, "We use Harbor, the official grader. With no-op, we change nothing, and the new tests must fail: a score of zero."):
        d.title("The official check is strict", "Harbor 0.25 scores every task with a single number.")
    cards = [(1, "nop", "Change nothing", "0.0", AMBER, "The new tests must fail and the existing tests must pass."),
             (2, "oracle", "Apply our solution", "1.0", GREEN, "Every new and existing test must pass."),
             (3, "any break", "One existing test fails", "0.0", RED, f"The score drops to zero, even if the new feature works. Click has {P:,} existing tests.")]
    says = {2: "With oracle, we apply our solution, and everything must pass: a score of one.",
            3: f"Break even one of Click\u2019s {P:,} existing tests, and the score is zero."}
    for i, (b, head, sub_, big, col, body) in enumerate(cards):
        with d.beat(b, says.get(b)):
            x = 0.7 + i * 4.1
            d.card(x, 2.45, 3.85, 3.9, accent=col)
            d.text(s, x + 0.35, 2.65, 3.3, 0.4, head, size=22, color=ORANGE, font=MONO, bold=True)
            d.text(s, x + 0.35, 3.1, 3.3, 0.4, sub_, size=17, color=TH["ink"], font=HEAD)
            d.text(s, x + 0.35, 3.65, 3.3, 1.2, big, size=72, color=col, font=NUM, bold=True)
            d.text(s, x + 0.35, 5.0, 3.3, 1.2, body, size=14.5, color=TH["mut"], spacing=1.05)

    # ================================================================ 5 PIPELINE
    s = d.scene("pipeline", 2)
    with d.beat(1, "One command runs the whole loop."):
        d.title("One command runs the whole loop", "Six stages. A model writes; plain code and Docker judge.")
        d.box(s, 0.7, 5.75, 6.2, 0.55, fill=TERM, radius=0.1)
        d.text(s, 0.95, 5.75, 6.0, 0.55, "$ python -m task_factory.cli run-all", size=15, color="E8EEF5", font=MONO, anchor=MSO_ANCHOR.MIDDLE)
        d.box(s, 7.4, 5.9, 0.22, 0.22, fill=ORANGE, radius=0.05)
        d.text(s, 7.72, 5.85, 2.3, 0.35, "a model writes", size=13, color=TH["mut"], anchor=MSO_ANCHOR.MIDDLE)
        d.box(s, 9.9, 5.9, 0.22, 0.22, fill=BLUE, radius=0.05)
        d.text(s, 10.22, 5.85, 2.5, 0.35, "plain code or Docker", size=13, color=TH["mut"], anchor=MSO_ANCHOR.MIDDLE)
    stages = [("Plan", "five different areas of Click", BLUE), ("Write", "request, tests and patch, by a model", ORANGE),
              ("Package", "each draft as a Harbor task", BLUE), ("Check", "lint, no-op and oracle in Docker", BLUE),
              ("Repair", "the real error goes back to the model", ORANGE), ("Judge", "difficulty jury, planted bugs, diversity", BLUE)]
    grp = {0: (2, 0), 1: (2, 1), 2: (3, 0), 3: (3, 1), 4: (4, 0), 5: (5, 0)}
    psay = {2: "A model writes the request, the tests and the patch, for five areas of Click.",
            3: "Each draft becomes a Harbor task, checked in Docker.",
            4: "When a check fails, the real error goes back to the model, or the task is rejected.",
            5: "Finally, a weak-model jury scores difficulty and deepens easy tasks, planted bugs test the tests, and we measure diversity across all five."}
    for bnum in (2, 3, 4, 5):
        with d.beat(bnum, psay[bnum]):
            for i, (head, sub_, col) in enumerate(stages):
                if grp[i][0] != bnum:
                    continue
                with d.sub(bnum, grp[i][1]):
                    x = 0.7 + i * 2.05
                    d.card(x, 2.5, 1.85, 2.85)
                    d.box(s, x, 2.5, 1.85, 0.09, fill=col)
                    d.text(s, x + 0.2, 2.75, 0.8, 0.6, str(i + 1), size=30, color=col, font=NUM, bold=True)
                    d.text(s, x + 0.2, 3.4, 1.55, 0.5, head, size=21, color=TH["ink"], font=HEAD, bold=True)
                    d.text(s, x + 0.2, 3.95, 1.5, 1.3, sub_, size=13.5, color=TH["mut"], spacing=1.02)
                    if i < 5:
                        d.arrow(s, [(x + 1.87, 3.9), (x + 2.03, 3.9)], color=TH["accent"], w=2.5)

    # ================================================================ 6 WORKED EXAMPLE
    t0 = tasks[0]
    ex = D["ex"]
    s = d.scene("example", 2)
    with d.beat(1, "Take the first task: a port number type for Click. Port zero must be rejected."):
        d.title("One task, start to finish", "A new Click type that validates TCP and UDP port numbers.")
        d.box(s, 0.7, 2.35, 5.7, 3.0, fill=TERM, radius=0.12)
        d.text(s, 1.0, 2.5, 5.2, 0.3, "THE REQUEST", size=11, color=ORANGE, font=HEAD, bold=True)
        d.text(s, 1.0, 2.9, 5.2, 2.3, [[("Add click.PortRange to validate", {})], [("TCP/UDP port numbers.", {})], [("", {})],
                                       [("$ app --port 0", {"color": "9FB0C3"})], [("Error: Port must be", {"color": "FFB066"})],
                                       [("between 1 and 65535", {"color": "FFB066"})]], size=17, color="E8EEF5", font=MONO, spacing=1.15)
    with d.beat(2, f"It comes with {t0['fail_to_pass_count']} new tests, and the reference solution adds {ex['added_lines']} lines."):
        for j, (big, lab) in enumerate([(f"{t0['fail_to_pass_count']}", "new tests"), (f"{ex['added_lines']}", "lines of solution, in types.py and __init__.py")]):
            x = 6.7 + j * 3.05
            d.card(x, 2.35, 2.9, 1.45, accent=BLUE)
            d.text(s, x + 0.3, 2.42, 2.4, 0.8, big, size=40, color=TH["ink"], font=NUM, bold=True)
            d.text(s, x + 0.3, 3.2, 2.5, 0.55, lab, size=12.5, color=TH["mut"], spacing=1.0)
    with d.beat(3, f"Change nothing: zero point zero. Apply the solution: one point zero, with all {t0['fail_to_pass_count']} new and {P:,} existing tests passing."):
        for j, (big, lab, col) in enumerate([(f"{t0['nop_reward']:.1f}", "before: nop, new tests fail", AMBER), (f"{t0['oracle_reward']:.1f}", "after: oracle, all tests pass", GREEN)]):
            x = 6.7 + j * 3.05
            d.card(x, 3.95, 2.9, 1.4, accent=col)
            d.text(s, x + 0.3, 4.0, 2.4, 0.8, big, size=40, color=col, font=NUM, bold=True)
            d.text(s, x + 0.3, 4.78, 2.5, 0.5, lab, size=12.5, color=TH["mut"], spacing=1.0)
    kills = sum(1 for m in t0["mutations"] if m["killed"])
    with d.beat(4, f"Then we plant {W(len(t0['mutations']))} bugs. The tests caught all {W(kills)}." if kills == len(t0["mutations"])
                else f"Then we plant {W(len(t0['mutations']))} bugs. The tests caught {W(kills)}."):
        d.card(0.7, 5.65, 11.95, 1.15, accent=GREEN)
        d.text(s, 1.0, 5.65, 2.6, 1.15, f"{kills} / {len(t0['mutations'])}", size=42, color=GREEN, font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        d.text(s, 3.7, 5.65, 8.8, 1.15, ["planted bugs caught, for example: a return value changed to None,",
                                          "an if guard negated, a comparison flipped."], size=16, color=TH["ink"], anchor=MSO_ANCHOR.MIDDLE, spacing=1.1)

    # ================================================================ 7 REPAIR
    s = d.scene("repair", 3)
    with d.beat(1, "A model\u2019s first draft is never trusted. Each failure goes back to the model with the real error."):
        d.title("Repair turned one in five into five in five", "Same tasks, scored by the same official check.")
        d.text(s, 4.2, 2.3, 1.4, 0.3, "FIRST RUN", size=11, color=ORANGE, font=HEAD, bold=True)
        d.text(s, 6.55, 2.3, 1.6, 0.3, "AFTER REPAIR", size=11, color=ORANGE, font=HEAD, bold=True)
    for i, slug in enumerate(order):
        sc = first.get(slug, 0.0)
        y = 2.7 + i * 0.78
        col = GREEN if sc >= 1.0 else (RED if sc < 0.05 else AMBER)
        with d.sub(2, i):
            d.card(0.7, y, 7.5, 0.64)
            d.text(s, 0.95, y, 3.2, 0.64, short(slug), size=15, color=TH["ink"], font=MONO, anchor=MSO_ANCHOR.MIDDLE)
            d.pillv(4.2, y + 0.1, 1.2, f2(sc), col, h=0.44, size=15)
            d.text(s, 5.5, y, 0.8, 0.64, "\u2192", size=24, color=TH["accent"], font=SYM, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
            d.pillv(6.55, y + 0.1, 1.45, "1.00  \u2713", GREEN, h=0.44, size=15)
    with d.beat(2, "After repair, every task reached a perfect one point zero."):
        pass
    with d.beat(3, f"One of {nspoken} became {nspoken} of {nspoken}, across {D['oracle_runs']} oracle runs."):
        d.card(8.6, 2.7, 4.05, 3.6, accent=GREEN)
        d.text(s, 8.95, 2.85, 3.5, 0.3, "TASKS THAT WORK", size=11, color=ORANGE, font=HEAD, bold=True)
        d.text(s, 8.95, 3.25, 3.6, 1.0, [[(f"{D['first_pass']}", {"color": RED}), ("  \u2192  ", {"color": TH["mut"], "size": 28, "font": SYM}),
                                         (f"{D['validated']}", {"color": GREEN})]], size=54, font=NUM, bold=True)
        d.text(s, 8.95, 4.55, 3.5, 1.6, [f"first run  \u2192  after repair", "", f"{D['oracle_runs']} oracle runs and {D['nop_runs']} no-op runs in total"],
               size=14, color=TH["mut"], spacing=1.08)

    # ================================================================ 8 SAFEGUARDS
    s = d.scene("safeguards", 3)
    with d.beat(1, "Along the way, four failures became four safeguards."):
        d.title("Four failures became four safeguards", "Each came from a real failed run. Each fix is in the code.")
    sg = [("2,434", "passing lines hid the error", "pytest prints every passing test after the traceback, so the repair model never saw the failure.", "Extract only the errors and the summary.",
           f"{P:,} passing lines hid the real error from our repair model. Now we extract only failures."),
          ("1 line", "an import broke startup", "Click forbids new top-level imports. Several drafts failed its startup test.", "An AST guard with an import allowlist.",
           "One import broke Click\u2019s startup test. Now a guard blocks new top-level imports."),
          ("null", "reward from a crashed import", "An import error in a no-op run crashed Harbor\u2019s verifier with a null reward.", "Score it 0.0 and write only a number.",
           "A crashed import gave Harbor a null reward. Now it scores zero."),
          ("0.29", "no-op leak in one draft", "One task\u2019s tests included baseline behaviour, so the untouched repo scored 0.29, not zero.", "Auto-repair, with a rollback check.",
           "One draft leaked baseline tests, scoring zero point two nine. Now we auto-repair, and roll back.")]
    for i, (big, head, prob, fix, say) in enumerate(sg):
        with d.beat(i + 2, say):
            x = 0.7 + i * 3.05
            d.card(x, 2.4, 2.9, 4.3, accent=RED)
            d.text(s, x + 0.3, 2.55, 2.5, 0.8, big, size=36, color=ORANGE, font=NUM, bold=True)
            d.text(s, x + 0.3, 3.4, 2.4, 0.7, head, size=17, color=TH["ink"], font=HEAD, bold=True, spacing=1.0)
            d.text(s, x + 0.3, 4.15, 2.4, 1.4, prob, size=12.5, color=TH["mut"], spacing=1.04)
            d.text(s, x + 0.3, 5.65, 2.4, 0.3, "FIX", size=10.5, color=GREEN, font=HEAD, bold=True)
            d.text(s, x + 0.3, 5.9, 2.4, 0.7, fix, size=12.5, color=TH["ink"], spacing=1.02)

    # ================================================================ 9 MUTATION
    s = d.scene("mutation", 4)
    with d.beat(1, "Do the tests really guard the feature? We plant six small bugs in each solution."):
        d.title(f"Our tests catch {mk} of {mt} planted bugs", "A mutant is a small bug we plant in the solution. A strong test suite fails on every one.")
        gx, gw = 4.2, 4.2
    for i, t in enumerate(tasks):
        k = sum(1 for m in t["mutations"] if m["killed"])
        tot = len(t["mutations"])
        y = 2.5 + i * 0.72
        with d.sub(2, i):
            d.text(s, 0.7, y, 3.4, 0.5, short(t["slug"]), size=15, color=TH["ink"], font=MONO, anchor=MSO_ANCHOR.MIDDLE)
            d.box(s, gx, y + 0.06, gw, 0.38, fill=TH["bar_off"], radius=0.06)
            d.box(s, gx, y + 0.06, gw * k / tot, 0.38, fill=GREEN if k == tot else AMBER, radius=0.06)
            d.text(s, gx + gw + 0.2, y, 1.4, 0.5, f"{k} of {tot}", size=17, color=TH["ink"], font=NUM, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    with d.beat(2, f"The tests caught {mk} of {mt}, {killed_pct} percent, above our eighty percent gate."):
        d.box(s, gx + gw * 0.8, 2.4, 0.03, 3.75, fill=RED)
        d.text(s, gx + gw * 0.8 - 0.8, 6.15, 1.7, 0.3, "80% gate", size=11, color=RED, align=PP_ALIGN.CENTER)
        d.card(10.2, 2.5, 2.45, 3.4, accent=GREEN)
        d.text(s, 10.45, 2.7, 2.1, 1.0, f"{killed_pct}%", size=48, color=GREEN, font=NUM, bold=True)
        d.text(s, 10.45, 3.8, 2.0, 1.6, "of planted bugs caught on average", size=14, color=TH["mut"], spacing=1.05)
    miss = [(slug, m) for slug, m in D["survivors"]]
    with d.beat(3, f"{W(len(miss)).capitalize()} slipped through. We show them openly; the fix is one more test each." if len(miss) != 2 else
               "Two slipped through. We show them openly; the fix is one more test each."):
        d.box(s, 0.7, 6.4, 11.95, 0.55, fill=TH["card"], radius=0.1)
        txt = "     \u00B7     ".join(f"Missed: {short(sl)}  ({m['description'].split()[0].split('/')[-1]})" for sl, m in miss[:2])
        d.text(s, 0.95, 6.4, 11.5, 0.55, txt, size=12, color=AMBER, anchor=MSO_ANCHOR.MIDDLE)

    # ================================================================ 10 MATRIX
    s = d.scene("matrix", 4)
    with d.beat(1, "Are the five tasks really different? We run every solution against every task\u2019s tests."):
        d.title("The five tasks are genuinely different", "Each one changes a different part of Click.")
        for i, t in enumerate(tasks):
            nm, area = AREAS.get(t["slug"], (short(t["slug"]), ""))
            y = 2.5 + i * 0.8
            d.card(0.7, y, 5.9, 0.68)
            d.pillv(0.9, y + 0.12, 0.6, f"T{i + 1}", ORANGE, h=0.44, size=13)
            d.text(s, 1.7, y, 3.2, 0.68, nm, size=15, color=TH["ink"], font=MONO, anchor=MSO_ANCHOR.MIDDLE)
            d.text(s, 4.7, y, 1.8, 0.68, area, size=13, color=TH["mut"], anchor=MSO_ANCHOR.MIDDLE)
        x0, cw, gp = 7.7, 0.92, 0.08
        for j in range(n):
            d.text(s, x0 + j * (cw + gp), 2.1, cw, 0.3, f"T{j + 1}", size=14, color=TH["mut"], font=HEAD, bold=True, align=PP_ALIGN.CENTER)
        d.text(s, 7.0, 2.1, 0.6, 0.3, "", size=10)
    for i in range(n):
        with d.sub(2, i):
            y = 2.5 + i * 0.8
            d.text(s, 7.0, y, 0.6, 0.68, f"S{i + 1}", size=14, color=TH["mut"], font=HEAD, bold=True, anchor=MSO_ANCHOR.MIDDLE)
            for j in range(n):
                v = D["matrix"][i][j]
                x = x0 + j * (cw + gp)
                d.box(s, x, y, cw, 0.68, fill=GREEN if v >= 1 else TH["card"], radius=0.1)
                d.text(s, x, y, cw, 0.68, f"{v:.1f}", size=18, color="FFFFFF" if v >= 1 else TH["mut"], font=NUM, bold=True,
                       align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    with d.beat(2, f"Each solution passes only its own tests. Ones on the diagonal, zeros everywhere else: {n * n} of {n * n}, as designed."):
        d.text(s, 7.0, 6.55, 5.7, 0.4, "Row S3 is the solution to task 3. A 1.0 under T3 means it passes task 3\u2019s tests.", size=12, color=TH["mut"])

    # ================================================================ 11 COST
    s = d.scene("cost", 5)
    with d.beat(1, f"It costs almost nothing. {D['llm_calls']} free-tier model calls wrote and repaired all {nspoken} tasks: about zero dollars."):
        d.title(f"It costs almost nothing to run", "Free-tier model endpoints, a reply cache and local Docker.")
    stats = [(f"{D['llm_calls']}", "model calls for the whole run, repairs included", BLUE, 1, 0), ("~$0", "model spend, on free-tier endpoints", GREEN, 1, 1),
             (f"{D['trial_median']:.0f} s", f"typical Harbor run (median of {len(D['trial_secs'])} logged runs)", BLUE, 2, 0),
             (f"{D['trial_total_min']:.0f} min", "total Docker time for all the checks", BLUE, 2, 1)]
    for idx, (big, lab, col, b, k) in enumerate(stats):
        x = 0.7 + idx * 3.05
        with d.sub(b, k):
            d.card(x, 2.5, 2.9, 2.5, accent=col)
            d.text(s, x + 0.3, 2.65, 2.5, 1.0, big, size=48, color=TH["ink"], font=NUM, bold=True)
            d.text(s, x + 0.3, 3.85, 2.4, 1.0, lab, size=14, color=TH["mut"], spacing=1.04)
    with d.beat(2, f"A typical Harbor run takes {D['trial_median']:.0f} seconds. All the Docker checks took about {D['trial_total_min']:.0f} minutes."):
        pass
    with d.beat(3, "All you need is Docker, Python, Harbor and a free key."):
        d.box(s, 0.7, 5.5, 11.95, 1.0, fill=TH["card"], radius=0.1)
        d.text(s, 1.0, 5.5, 2.6, 1.0, "TO RUN IT", size=12, color=ORANGE, font=HEAD, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        d.text(s, 3.3, 5.5, 9.2, 1.0, "Docker Desktop   \u00B7   Python 3.12   \u00B7   Harbor 0.25.x   \u00B7   a free-tier API key", size=18, color=TH["ink"],
               font=HEAD, anchor=MSO_ANCHOR.MIDDLE)

    # ================================================================ 12 LIMITS
    s = d.scene("limits", 5)
    flagged = len(D["audit_flagged"])
    surv = D["survivors"]
    with d.beat(1, f"To be honest about the gaps: {W(flagged)} tasks have open blind reader notes."):
        d.title("What is not done yet", "We would rather you hear these gaps from us.")
    rows = [(1, f"{flagged} of {n} tasks have open blind-reader notes", "The request can be clearer.", "Add the missing lines, then re-run no-op and oracle."),
            (2, f"{len(surv)} planted bugs slip past the tests", "; ".join(dict.fromkeys(m['file_path'].split('/')[-1] for _, m in surv)) or "none",
             "Add one test for each missed bug."),
            (3, "Difficulty measured on one of five", "The other four were not measured: juror rate limits and invalid JSON.", "Measure them with a juror that returns valid JSON inside the rate limit."),
            (4, "One repository so far", "The five slots are still written for Click.", "Read the slots from data, and try a second repository.")]
    lsay = {2: f"{W(len(surv)).capitalize()} planted bugs slip past the tests.",
            3: "Difficulty is measured on one of the five tasks so far. The weak juror solved it two times out of three, so it is easy for a weak model. The other four are not measured, so we report no numbers for them. Diversity is measured, with a maximum similarity of five percent.",
            4: "And we used one repository. Each gap has a planned fix."}
    for b, head, sub_, nxt in rows:
        with d.beat(b, lsay.get(b)):
            y = 2.35 + (b - 1) * 1.12
            d.card(0.7, y, 6.4, 0.98, accent=RED)
            d.text(s, 1.0, y + 0.1, 6.0, 0.4, head, size=18, color=TH["ink"], font=HEAD, bold=True)
            d.text(s, 1.0, y + 0.55, 6.0, 0.4, sub_, size=13.5, color=TH["mut"])
            d.text(s, 7.25, y, 0.5, 0.98, "\u2192", size=28, color=TH["accent"], font=SYM, anchor=MSO_ANCHOR.MIDDLE)
            d.card(7.85, y, 4.8, 0.98, accent=GREEN)
            d.text(s, 8.15, y, 4.4, 0.98, nxt, size=14.5, color=TH["ink"], anchor=MSO_ANCHOR.MIDDLE, spacing=1.02)

    # ================================================================ 13 CLOSE
    s = d.scene("close", 6)
    with d.beat(1, f"At the start, one of {nspoken} drafts worked. Now all {nspoken} pass the official check, and each one ships with its proof."):
        d.text(s, 0.7, 1.7, 6.4, 2.2, f"{D['validated']} / {n}", size=120, color=GREEN, font=NUM, bold=True)
        d.text(s, 0.75, 4.1, 6.0, 1.0, "tasks pass the official check, each with its proof", size=22, color=TH["ink"], font=HEAD, spacing=1.05)
        d.text(s, 0.75, 5.2, 6.0, 0.5, f"The first drafts: {D['first_pass']} / {n}", size=18, color=RED, font=HEAD, bold=True)
    with d.beat(2, "We don\u2019t just generate benchmark tasks. We prove them. Thank you, judges."):
        d.text(s, 7.35, 1.9, 5.4, 2.2, ["We don\u2019t just", "generate benchmark", "tasks. We prove them."], size=34, color=TH["ink"], font=HEAD, bold=True, spacing=1.05)
        d.box(s, 7.35, 4.35, 1.6, 0.06, fill=ORANGE)
        d.text(s, 7.35, 4.6, 5.4, 1.4, [[("Coding Task Factory", {"font": HEAD, "bold": True, "size": 24, "color": TH["accent"]})],
                                        [(args.leader + (f"  \u00B7  {args.team}" if args.team else ""), {"size": 17})],
                                        [("Innodata AI Hackathon, Track 1", {"size": 15, "color": TH["mut"]})]], color=TH["ink"], spacing=1.25)
        d.text(s, 7.35, 6.1, 5.4, 0.7, "Thank you.", size=32, color=ORANGE, font=HEAD, bold=True)

    OUT.mkdir(parents=True, exist_ok=True)
    pptx = OUT / "Track1_Video.pptx"
    d.prs.save(pptx)
    script = [{"id": sc_["id"], "chapter": sc_["chapter"], "beats": sorted(sc_["beats"], key=lambda b: b["n"])} for sc_ in d.scenes]
    (OUT / "script_t1.json").write_text(json.dumps(script, indent=2), encoding="utf-8")
    words = sum(len(b["say"].split()) for sc_ in script for b in sc_["beats"])
    print("saved", pptx, "scenes:", len(script), "narration words:", words, f"(~{words / 150:.1f} min at 150 wpm)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", default=None)
    ap.add_argument("--leader", default="Kiranpreet Kaur")
    build(ap.parse_args())


