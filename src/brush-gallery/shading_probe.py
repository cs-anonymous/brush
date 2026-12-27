"""Inspect the published layer example from Zhang et al., arXiv:2603.14925v2, Fig. 7."""

import base64
import json
from pathlib import Path
from io import BytesIO

import cv2
import numpy as np
from PIL import Image

root = Path(__file__).resolve().parents[2] / "build"
paper = root / "brush-four/paper"
dest = root / "brush-albedo"


def rgba(name):
    return (
        np.array(Image.open(paper / (name + ".png")).convert("RGBA")).astype("f") / 255
    )


def over(a, layer):
    return a * (1 - layer[:, :, 3:]) + layer[:, :, :3] * layer[:, :, 3:]


def edges(a, t, mask):
    smoothed = np.rint(cv2.GaussianBlur(a, (5, 5), 1) * 255).astype("u1")
    return (cv2.Canny(smoothed, t, 2 * t, L2gradient=True) > 0) & mask


def encode(blob):
    return "data:image/png;base64," + base64.b64encode(blob).decode()


def run():
    dest.mkdir(exist_ok=True)
    names = ["input", "flat", "shadow", "highlight", "lineart", "recomposition"]
    urls = {k: encode((paper / (k + ".png")).read_bytes()) for k in names}
    f, s, h = map(rgba, names[1:4])
    b = f[:, :, :3] * f[:, :, 3:] + 1 - f[:, :, 3:]
    d = over(b, s)
    c = over(d, h)
    mask = cv2.erode((f[:, :, 3] > 0.95).astype("u1"), np.ones((7, 7), "u1")).astype(
        bool
    )
    stats = []
    for t in (20, 30, 40, 60):
        flat = edges(b, t, mask)
        nearby = cv2.dilate(flat.astype("u1"), np.ones((5, 5), "u1"))
        x = edges(c, t, mask)
        extra = x & (nearby == 0)
        stats.append(
            dict(
                low=t,
                high=2 * t,
                flat=int(flat.sum()),
                withShadow=int(edges(d, t, mask).sum()),
                lit=int(x.sum()),
                unmatched=int(extra.sum()),
                fraction=float(extra.sum() / x.sum()),
            )
        )
        if t == 30:
            rgb = np.full(b.shape, 255, "u1")
            rgb[mask] = [238, 241, 245]
            rgb[flat] = [0, 108, 112]
            rgb[extra] = [211, 65, 22]
            buf = BytesIO()
            Image.fromarray(rgb).save(buf, format="PNG")
            urls["edges"] = encode(buf.getvalue())
    (dest / "edges.json").write_text(json.dumps(stats, indent=2))
    page = (
        Path(__file__)
        .with_suffix(".html")
        .read_text()
        .replace("/*IMAGES*/", json.dumps(urls))
    )
    (dest / "index.html").write_text(page)


if __name__ == "__main__":
    run()
