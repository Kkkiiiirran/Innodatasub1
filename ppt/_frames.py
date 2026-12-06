import cv2, sys, json
from pathlib import Path
import os
v = Path(__file__).with_name("video") / os.environ.get("VIDEO", "PipingFlow_Walkthrough.mp4")
cap = cv2.VideoCapture(str(v))
fps = cap.get(cv2.CAP_PROP_FPS); n = cap.get(cv2.CAP_PROP_FRAME_COUNT)
print("fps", fps, "dur", n / fps, "size", cap.get(3), cap.get(4))
times = [float(x) for x in sys.argv[1:]] or [2, 12, 30, 60, 90, 120, 150, 180, 210, 235]
out = Path(__file__).with_name("video") / "frames"; out.mkdir(exist_ok=True)
tiles = []
for t in times:
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, f = cap.read()
    if ok:
        f = cv2.resize(f, (640, 360)); cv2.putText(f, f"{t}s", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 2); tiles.append(f)
import numpy as np
cols = 2
while len(tiles) % cols: tiles.append(np.zeros_like(tiles[0]))
rows = [np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]
for k in range(0, len(rows), 3):
    cv2.imwrite(str(out / f"sheet_{k // 3}.png"), np.vstack(rows[k:k + 3]))
print("sheets", (len(rows) + 2) // 3)

