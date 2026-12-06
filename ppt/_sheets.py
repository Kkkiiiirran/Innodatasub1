import cv2, numpy as np, sys
from pathlib import Path
d = Path(sys.argv[1]); n = len(list(d.glob("*.[Pp][Nn][Gg]")))
ims = []
for i in range(1, n + 1):
    f = cv2.imread(str(next(d.glob(f"Slide{i}.[Pp][Nn][Gg]"))))
    f = cv2.resize(f, (960, 540)); cv2.putText(f, str(i), (8, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255), 2); ims.append(f)
out = d / "sheets"; out.mkdir(exist_ok=True)
for k in range(0, n, 4):
    g = ims[k:k + 4]
    while len(g) < 4: g.append(np.zeros_like(ims[0]))
    cv2.imwrite(str(out / f"s{k // 4}.png"), np.vstack([np.hstack(g[:2]), np.hstack(g[2:])]))
print((n + 3) // 4)
