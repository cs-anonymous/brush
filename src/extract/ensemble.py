"""Select complete centerline proposals using the frozen B6A renderer's ink model."""

from collections import Counter
import json
import sys
import numpy as np
import cv2
from PIL import Image
from scipy.ndimage import gaussian_filter1d, median_filter
from paths import here, root, prior, keys, curves

sys.path.insert(0, str(here / "src/brush-gallery"))
from compress import alpha, b6, b3, experiment, optimize  # noqa: E402

S = 960 / 1024


def proposal(p, ink):
    """Fit one B6A path, estimating ink across normals, robust to narrow crossings."""
    if len(p) < 2 or not np.isfinite(p).all():
        return
    xy = p * S
    if xy.min() < -3 or xy.max() > 963:
        return
    if np.linalg.norm(np.diff(xy, axis=0), axis=1).sum() < 12:
        return
    pts = cv2.approxPolyDP(xy.astype(np.float32), 0.65, False).reshape(-1, 2)
    if len(pts) < 2:
        return
    anchors = b6.split(np.rint(pts * 4).astype(int), 26)
    x = b3.curve(anchors / 4)
    d = b3.arclength(x)
    if d[-1] < 12 or len(anchors) > 3 + d[-1] / 4:
        return
    # Suppress folds and excursions from the original centerline.
    v = np.gradient(x, axis=0)
    v /= np.maximum(1e-8, np.linalg.norm(v, axis=1, keepdims=True))
    if np.min((v[2:] * v[:-2]).sum(1)) < 0.1:
        return
    n = v[:, ::-1] * [1, -1]
    coords = (
        x[:, None, :] + n[:, None, :] * np.arange(-4, 4.1, 0.5)[None, :, None] - 0.5
    )
    cuts = cv2.remap(ink, coords.astype(np.float32), None, cv2.INTER_LINEAR)
    if np.mean(cuts[:, 8] > 0.09) < 0.7:
        return
    # Count contiguous ink only, stopping at a light gap on either side.
    w = cuts[:, 8].copy()
    for wing in (cuts[:, 7::-1], cuts[:, 9:]):
        w += (wing * np.minimum.accumulate(wing > 0.055, axis=1)).sum(1)
    w = gaussian_filter1d(median_filter(w * 0.5, 9), 3).clip(0.08, 7)
    y = np.interp(experiment.u * d[-1] / 100, d, w)
    t, values = experiment.fit(y, d[-1], len(anchors))
    g = b6.geometry(anchors, 26)
    for a in (1.0, 0.65):
        yield alpha.encode(experiment.widths(t, np.array(values) * a, 32)) + "\t" + g


class Ink:
    def __init__(self, source, index, line):
        self.source, self.index, self.line = source, index, line
        width, geometry = line.split("\t", 1)
        local = optimize.Local(alpha.decode(width) + "\t" + geometry)
        y, x = local.box
        i, j = np.nonzero(local.alpha)
        self.ids = (i + y.start) * 960 + j + x.start
        self.tau = -np.log(np.maximum(1 - local.alpha[i, j], 1e-8))
        self.cost = 1.8 + 0.09 * len(local.t)


def select(base, pool, target):
    """Compose antialiased masks with optical depths. Score all variants in context."""
    total = np.zeros(target.size)
    ref = target.ravel()
    active = list(base)
    for p in base:
        total[p.ids] += p.tau

    def gain(p, sign=1):
        z = total[p.ids]
        blank = 1 - ref[p.ids]
        before = np.exp(-z)
        after = np.exp(-(z + sign * p.tau))
        return (np.abs(blank - before) - np.abs(blank - after)).sum()

    # Choose at most one width per source path. Penalize duplicated ink.
    def score(p):
        added = (np.exp(-total[p.ids]) * (-np.expm1(-p.tau))).sum()
        return gain(p) - p.cost - 0.09 * added

    ranked = sorted(pool, key=lambda group: max(map(score, group)), reverse=True)
    for group in ranked:
        p = max(group, key=score)
        if score(p) > 0:
            total[p.ids] += p.tau
            active.append(p)
    # Take out redundant strokes only if the actual L1 residual does not rise.
    for p in reversed(active.copy()):
        if gain(p, -1) >= -1e-7:
            total[p.ids] -= p.tau
            active.remove(p)
    return active


def run(k, high=False):
    out = root / k
    out.mkdir(parents=True, exist_ok=True)
    folder = here / "build/scales" / k
    src = folder / ("crop/2048" if high else "crop/1024")
    if not high:
        assert (src / "line.png").read_bytes() == (
            prior / f"inputs/{k}.png"
        ).read_bytes()
    box = json.loads((folder / "box.json").read_text())
    Image.open(here / "build/extract" / k / "original.png").crop(box).resize(
        (1024, 1024), Image.Resampling.LANCZOS
    ).save(out / "original.png")
    target = 1 - cv2.resize(
        cv2.imread(str(src / "line.png"), 0).astype(np.float32) / 255,
        (960, 960),
        interpolation=cv2.INTER_AREA,
    )
    a, b, *rows = (src / "final.brush").read_text().splitlines()
    base = [Ink("VMV", i, row) for i, row in enumerate(rows)]
    counts = Counter()
    pool = []
    parts = []

    def candidates():
        yield from curves(k)
        if high:
            for row in (folder / "crop/1024/final.brush").read_text().splitlines()[2:]:
                _, origin, tail = row.split("\t")
                yield "VMV1024", b3.curve(b6.anchors(origin, tail, 26)) / S

    for name, p in candidates():
        index = counts[name]
        counts[name] += 1
        group = [Ink(name, index, row) for row in proposal(p, target)]
        if group:
            pool.append(group)
        # Optional ablation: allow individual native Bézier segments as well.
        if name in ("Liu", "GVS") and len(p) > 49:
            for j in range((len(p) - 1) // 48):
                options = [
                    Ink(name + "Seg", f"{index}.{j}", row)
                    for row in proposal(p[j * 48 : j * 48 + 49], target)
                ]
                if options:
                    parts.append(options)

    def write(label, active):
        text = "\n".join([a, b] + [p.line for p in active]) + "\n"
        assert alpha.convert(alpha.convert(text, True)) == text
        (out / f"{label}.brush").write_text(text)
        metadata = [[p.source, p.index] for p in active]
        assert len(set(map(tuple, metadata))) == len(active)
        (out / f"{label}.json").write_text(json.dumps(metadata))
        print(k, label, dict(Counter(p.source for p in active)), flush=True)

    print(k, counts, len(pool), flush=True)
    if high:
        write("hiBase", base)
        write("hiPruned", select(base, [], target))
        write(
            "hiOther",
            select(base, [g for g in pool + parts if g[0].source != "VMV1024"], target),
        )
        write(
            "hiScale",
            select(base, [g for g in pool if g[0].source == "VMV1024"], target),
        )
        write("hiMix", select(base, pool + parts, target))
        return
    write("base", base)
    write("pruned", select(base, [], target))
    write(
        "classic",
        select(base, [g for g in pool if g[0].source not in ("GVS", "Liu")], target),
    )
    write("fusion", select(base, pool, target))
    write("segments", select(base, pool + parts, target))
    (out / "counts.json").write_text(json.dumps(counts))


if __name__ == "__main__":
    for key in sys.argv[1:] or keys:
        run(key)
        run(key, high=True)
