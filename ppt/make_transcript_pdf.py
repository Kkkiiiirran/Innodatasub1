"""Write the narration transcript of the Track 2 walkthrough to a PDF.

Reads ppt/video/script.json (the exact text that was voiced) and writes
ppt/video/PipingFlow_Transcript.pdf.
"""
import json
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, Spacer, SimpleDocTemplate, KeepTogether

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "ppt" / "video" / "script.json"
OUT = ROOT / "ppt" / "video" / "PipingFlow_Transcript.pdf"

# Same spoken-form fix used in the transcript shown in chat.
FIX = {"P and ID": "P&ID"}

SCENE_TITLES = {
    "hook": "Hook",
    "title": "Title",
    "problem": "Problem",
    "idea": "Idea",
    "routes": "Three independent routes",
    "twins": "Twin pairs",
    "selftest": "Self-test",
    "results": "Results",
    "skills": "Skills and difficulty",
    "product": "Training pack",
    "stack": "Stack and cost",
    "limits": "Limitations",
    "close": "Close",
}


def clean(text: str) -> str:
    for a, b in FIX.items():
        text = text.replace(a, b)
    return escape(text)


def main() -> None:
    scenes = json.loads(SCRIPT.read_text(encoding="utf-8"))

    base = getSampleStyleSheet()
    title = ParagraphStyle("T", parent=base["Title"], fontName="Helvetica-Bold", fontSize=20, leading=24,
                           spaceAfter=4, alignment=0)
    sub = ParagraphStyle("S", parent=base["Normal"], fontName="Helvetica", fontSize=10, leading=13,
                         textColor="#555555", spaceAfter=14)
    head = ParagraphStyle("H", parent=base["Heading3"], fontName="Helvetica-Bold", fontSize=11.5, leading=15,
                          textColor="#176EB7", spaceBefore=10, spaceAfter=4)
    line = ParagraphStyle("L", parent=base["Normal"], fontName="Helvetica", fontSize=10.5, leading=15,
                          leftIndent=16, firstLineIndent=-16, spaceAfter=3)

    story = [
        Paragraph("PipingFlow walkthrough: transcript", title),
        Paragraph("Track 2, team Line of Sight, Kiranpreet Kaur. Narration text as voiced in "
                  "PipingFlow_Walkthrough.mp4 (about 4 minutes).", sub),
    ]

    n = 0
    for sc in scenes:
        label = SCENE_TITLES.get(sc["id"], sc["id"].title())
        block = [Paragraph(clean(label), head)]
        for b in sc["beats"]:
            n += 1
            block.append(Paragraph(f"<b>{n}.</b>&nbsp;&nbsp;{clean(b['say'])}", line))
        story.append(KeepTogether(block[:2]))
        story.extend(block[2:])
    story.append(Spacer(1, 10))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor("#777777")
        canvas.drawString(20 * mm, 12 * mm, "PipingFlow walkthrough transcript")
        canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=18 * mm, bottomMargin=20 * mm,
                            title="PipingFlow walkthrough transcript", author="Line of Sight")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    print("saved", OUT, "lines:", n)


if __name__ == "__main__":
    main()
