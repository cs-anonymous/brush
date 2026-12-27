"""Extract black line references, then encode those masks as B2 round pen strokes."""

import argparse
from pathlib import Path
import json

import cv2
import numpy as np
import tiktoken
from skimage.morphology import skeletonize

import tsv
from brush import SIDE


def extract(path, threshold):
    raw = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if raw is None or raw.dtype != np.uint8:
        raise ValueError("Expected an 8-bit image")
    if raw.ndim == 3:
        gray = cv2.cvtColor(raw, cv2.COLOR_BGR2GRAY)
        if raw.shape[2] == 4:
            gray = 255 - (
                (255 - gray.astype(np.float32)) * raw[:, :, 3] / 255
            ).round().astype(np.uint8)
    else:
        gray = raw
    h, w = gray.shape
    scale = (SIDE - 16) / max(h, w)
    gray = cv2.resize(
        gray,
        (round(w * scale), round(h * scale)),
        interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC,
    )
    # Dark, narrow marks relative to the surrounding paper. Reject broad flat interiors.
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13))
    contrast = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, kernel)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(
        (contrast >= threshold).astype("uint8")
    )
    keep = stats[:, cv2.CC_STAT_AREA] >= 3
    keep[0] = False
    mask = np.full((SIDE, SIDE), 255, np.uint8)
    h, w = gray.shape
    x, y = (SIDE - w) // 2, (SIDE - h) // 2
    mask[y : y + h, x : x + w][keep[labels]] = 0
    return mask


def paths(mask):
    # Trace each undirected edge once. Skip diagonal shortcuts across a right angle.
    pixels = set(zip(*np.nonzero(skeletonize(mask == 0).T)))
    graph = {p: set() for p in pixels}
    for x, y in pixels:
        for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)):
            q = x + dx, y + dy
            if q in pixels and not (
                dx and dy and ((x + dx, y) in pixels or (x, y + dy) in pixels)
            ):
                graph[x, y].add(q)
                graph[q].add((x, y))
    isolated = {p for p in pixels if not graph[p]}
    stops = {p for p in pixels if len(graph[p]) != 2}
    for start in sorted(stops) + sorted(pixels - stops):
        if start in isolated:
            yield np.array([start], np.float32)
        while graph[start]:
            path = [start]
            while graph[path[-1]]:
                p = path[-1]
                q = min(graph[p])
                graph[p].remove(q)
                graph[q].remove(p)
                path.append(q)
                if q in stops:
                    break
            yield np.array(path, np.float32)


def geometry(pts):
    def letter(v):
        return "_" if v == 0 else chr((96 if v > 0 else 64) + abs(v))

    absolute = list(map(tsv.pair, pts))
    short = ["s", absolute[0]]
    for delta, point in zip(np.diff(pts, axis=0), absolute[1:]):
        short.append("".join(map(letter, delta)) if max(abs(delta)) <= 26 else point)
    return " ".join(
        short
        if len(pts) > 2 and len(" ".join(short)) < len(" ".join(absolute))
        else absolute
    )


def encode(mask, tol):
    if (
        mask.shape != (SIDE, SIDE)
        or not np.isin(mask, [0, 255]).all()
        or mask.min() != 0
    ):
        raise ValueError("Expected a nonempty black-on-white 960 × 960 reference")
    dist = cv2.distanceTransform(255 - mask, cv2.DIST_L2, 5)
    # A two-pixel stripe and a one-pixel stripe can have the same distance
    # transform. Local ink coverage helps distinguish their diameters.
    density = cv2.GaussianBlur((255 - mask).astype(np.float32) / 255, (7, 7), 1.2)
    diameter = np.maximum(2 * dist - 0.65, np.minimum(2 * dist, 3.3 * density))
    rows = []
    for path in paths(mask):
        # Bound spacing before spline interpolation to avoid overshoot near corners.
        pieces = [
            cv2.approxPolyDP(path[i : i + 9], tol, False).reshape(-1, 2)
            for i in range(0, len(path) - 1, 8)
        ]
        pts = np.vstack([path[:1]] + [part[1:] for part in pieces]).astype(int)
        widths = np.maximum(1, np.rint(diameter[pts[:, 1], pts[:, 0]])).astype(int)
        if np.ptp(widths) == 0:
            widths = widths[:1]
        rows.append(dict(W=" ".join(map(str, widths)), G=geometry(pts * 2 + 1)))
    return tsv.score(2, 1, rows)


def run(folder, tol):
    ref = cv2.imread(str(folder / "source.png"), cv2.IMREAD_GRAYSCALE)
    code = encode(ref, tol)
    (folder / "score.tsv").write_text(code)
    rec = tsv.image(code)[:, :, 0]
    cv2.imwrite(str(folder / "render.png"), rec)
    binary = np.where(rec < 128, 0, 255).astype("uint8")
    cv2.imwrite(str(folder / "binary.png"), binary)
    a, b = 255 - ref, 255 - rec
    stats = dict(
        strokes=len(code.splitlines()) - 2,
        tokens=len(tiktoken.get_encoding("o200k_base").encode(code)),
        dice=float(2 * np.minimum(a, b).sum() / (a.sum() + b.sum())),
        binary_dice=float(
            2
            * np.sum((ref == 0) & (binary == 0))
            / (np.sum(ref == 0) + np.sum(binary == 0))
        ),
    )
    (folder / "metrics.json").write_text(json.dumps(stats, indent=2))
    print(folder, stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--input",
        type=Path,
        help="Extract source.png first. Omit to reuse a checked reference.",
    )
    parser.add_argument("--threshold", type=int, default=45)
    parser.add_argument("--tol", type=float, default=0.55)
    args = parser.parse_args()
    args.folder.mkdir(parents=True, exist_ok=True)
    if args.input:
        cv2.imwrite(
            str(args.folder / "source.png"), extract(args.input, args.threshold)
        )
    run(args.folder, args.tol)
