"""Contact sheet of a recorded take at each marker (for review)."""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

d = Path(sys.argv[1]); m = json.loads((d / "manifest.json").read_text())
fr = m["frames"]; t0 = fr[0]["t"]
def at(t):
    best = fr[0]
    for f in fr:
        if f["t"] <= t: best = f
        else: break
    return best
marks = [x for x in m["markers"]]
W, H, cols = 480, 270, 4
rows = (len(marks) + cols - 1) // cols
sheet = Image.new("RGB", (W * cols, (H + 22) * rows), "black"); dr = ImageDraw.Draw(sheet)
for i, mk in enumerate(marks):
    f = at(mk["t"] + 0.6)
    im = Image.open(d / f["file"]).convert("RGB").resize((W, H))
    x, y = (i % cols) * W, (i // cols) * (H + 22)
    sheet.paste(im, (x, y + 22)); dr.text((x + 4, y + 4), f"{mk['label']}  t={mk['t'] - t0:.1f}s", fill="white")
out = d.parent / f"{d.name}_contact.jpg"; sheet.save(out, quality=80); print(out, f"{len(fr)} frames, span {fr[-1]['t'] - t0:.1f}s")
