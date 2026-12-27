"""Fit effective black nib diameters on the neural paths. Preserve path order."""

import json
from pathlib import Path
import sys
import cv2
from ink_coverage import coverage
import numpy as np
from scipy.ndimage import map_coordinates, median_filter, gaussian_filter1d

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1] / "brush"))
import tsv  # noqa: E402
from brush import SIDE, save  # noqa: E402


def widths(ink, p, conservative):
    if len(p) == 1:
        return np.ones(1)
    tangent = np.gradient(gaussian_filter1d(p, 1, axis=0, mode="nearest"), axis=0)
    n = tangent[:, ::-1] * [-1, 1]
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
    # Integrate contiguous darkness on each side of the center, in quarter pixels.
    a = p[:, None, :] + n[:, None, :] * np.arange(-24, 25)[None, :, None] / 4
    v = map_coordinates(ink, [a[:, :, 1], a[:, :, 0]], order=1)
    total = v[:, 24].copy()
    if not conservative:
        for side in (v[:, 23::-1], v[:, 25:]):
            total += (side * np.minimum.accumulate(side > 0.055, axis=1)).sum(1)
        return np.clip(
            gaussian_filter1d(median_filter(total / 4, size=5), 0.75), 0.5, 7
        )
    peak = v[:, 21:28].max(axis=1)
    for side in (v[:, 23::-1], v[:, 25:]):
        # Reject adjacent parallel ink past the first valley.
        valid = (side > np.maximum(0.06, 0.22 * peak[:, None])) & (
            side < np.minimum.accumulate(side, axis=1) + 0.16
        )
        total += (side * np.minimum.accumulate(valid, axis=1)).sum(1)
    # Bound implausible widths at crossings using the darkness near the center.
    total = np.minimum(
        total, 4 * (0.34 + 1.7 * peak + 4 * np.maximum(peak - 0.85, 0) / 0.15)
    )
    return np.clip(gaussian_filter1d(median_filter(total / 4, size=9), 1.25), 0.38, 7)


def candidate(data, ink, conservative):
    ratio = SIDE / data["size"]
    rows = []
    for raw in data["paths"]:
        p = np.array(raw, float)
        xy = np.round(p * ratio * 8).astype(int)
        keep = np.r_[True, (np.diff(xy, axis=0) != 0).any(axis=1)]
        p, xy = p[keep], xy[keep]
        width = np.rint(widths(ink, p - 0.5, conservative) * ratio * 16).astype(int)
        rows.append(" ".join(map(str, width)) + "\t" + " ".join(map(tsv.pair, xy)))
    text = f"!!B2 {SIDE} 8 16\n**W\t**G\n" + "\n".join(rows) + "\n"

    g, q, parsed, _ = tsv.parse(text)
    assert len(parsed) == len(data["paths"])
    rendered = tsv.image(text)

    target = cv2.resize(ink, (SIDE, SIDE), interpolation=cv2.INTER_AREA)
    y = 1 - rendered[:, :, 0].astype(float) / 255
    dice = 2 * np.minimum(y, target).sum() / (y + target).sum()
    return dice, text, rendered


def export(src):
    k = src.stem
    data = json.loads(src.read_text())
    ink = coverage(here / f"{k}-input.png")
    candidates = [candidate(data, ink, flag) for flag in (False, True)]
    dice, text, rendered = max(candidates, key=lambda c: c[0])
    (here / f"{k}.brush").write_text(text)
    save(here / f"{k}-render.png", rendered)
    print(k, len(data["paths"]), [round(c[0], 4) for c in candidates], round(dice, 4))


if __name__ == "__main__":
    for src in [here / f"{k}.json" for k in sys.argv[1:]] or sorted(here.glob("*.json")):
        export(src)
