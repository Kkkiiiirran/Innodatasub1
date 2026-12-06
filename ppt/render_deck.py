"""Export a pptx to PNG slides (+ optional PDF) via PowerPoint.  python ppt/render_deck.py <pptx> <outdir> [pdf]"""
import sys
from pathlib import Path
import win32com.client

src, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
pdf = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else None
out.mkdir(parents=True, exist_ok=True)
for f in out.glob("*.PNG"): f.unlink()
for f in out.glob("*.png"): f.unlink()
app = win32com.client.Dispatch("PowerPoint.Application")
p = app.Presentations.Open(str(src), True, False, False)
try:
    p.Export(str(out), "PNG", 1280, 720)
    if pdf:
        p.SaveAs(str(pdf), 32)
finally:
    p.Close(); app.Quit()
print("slides", len(list(out.glob("*.[Pp][Nn][Gg]"))))
