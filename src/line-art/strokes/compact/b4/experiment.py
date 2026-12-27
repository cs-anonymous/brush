"""Compare low-dimensional width envelopes and reversible delta spellings."""

import csv
import sys
from pathlib import Path
import numpy as np
import cv2
from scipy.ndimage import gaussian_filter1d
from scipy.interpolate import PchipInterpolator
import tiktoken

here = Path(__file__).resolve().parent
sys.path[:0] = [str(here.parents[3] / "brush"), str(here.parents[1])]
import b3  # noqa: E402
import b4  # noqa: E402
import tsv  # noqa: E402
from brush import save  # noqa: E402
from ink_coverage import coverage  # noqa: E402

enc = tiktoken.get_encoding("o200k_base")
U = np.linspace(0, 1, 81)


def fit(row, n):
    # Use dense B2 measurements, not previously compressed B3 widths.
    d = b3.arclength(tsv.anchors(row, 8))
    w = np.interp(U * d[-1], d, np.fromstring(row["W"], sep=" ") / 2)
    y = gaussian_filter1d(w, 2.2, mode="nearest")
    base = max(1, round(np.median(y)))
    if n < 2 or d[-1] < 5:
        return str(base)
    # Robust loss, complexity penalty, no interior valleys or forced taper.
    weights = 1 + 2 * (np.abs(U - 0.5) > 0.43)

    def loss(pred):
        return np.average(np.abs(y - pred), weights=weights, axis=-1)

    best = (loss(base), str(base))
    a, c = np.maximum(1, np.rint([np.median(y[:5]), np.median(y[-5:])])).astype(int)
    penalty = 0.065 + 0.008 * base
    if a != c:
        best = min(best, (loss(a + (c - a) * U) + penalty, f"{a} {c}"))
    if n >= 3 and d[-1] >= 10:
        for pos in (25, 40, 50, 60, 75):
            # At a strict maximum the middle PCHIP derivative is zero.
            left, right = min(a, base), min(c, base)
            v = np.arange(
                max(left, right) + 1, max(left, right, round(np.percentile(y, 94))) + 2
            )
            curves = PchipInterpolator(
                [0, pos / 100, 1],
                np.array([np.full_like(v, left), v, np.full_like(v, right)]),
            )(U).T
            costs = loss(curves) + penalty * 1.6
            j = np.argmin(costs)
            best = min(best, (costs[j], f"{left} {pos}:{v[j]} {right}"))
    return best[1]


def dice(x, y):
    return round(float(2 * np.minimum(x, y).sum() / (x.sum() + y.sum())), 5)


def run(k):
    src = here.parent / "smooth" / f"{k}.brush"
    old = src.read_text()
    dense = tsv.parse((here.parents[1] / f"{k}.brush").read_text())[2]
    codes = {m: [] for m in ("mixed", "signed", "unary", "dot_tight", "dot", "excel")}
    n3 = n4 = over = 0
    counts = [0, 0, 0]
    for r, line in zip(dense, old.splitlines()[2:], strict=True):
        w, g = line.split("\t")
        xy = (b3.anchors(g) * 4).astype(int)
        n3 += len(w.split())
        over += len(w.split()) > len(xy)
        w = fit(r, len(xy))
        n = len(w.split())
        counts[n - 1] += 1
        n4 += n
        assert n <= len(xy)
        first = tsv.pair(xy[0])
        moves = np.diff(xy, axis=0)

        def unary(x):
            if not x:
                return "_"
            q, v = divmod(abs(int(x)) - 1, 26)
            return "+" * q + b3.delta((1 + v) * np.sign(x))

        def spell(fn, sep=" ", axis=""):
            return (
                first + " " + sep.join(fn(x) + axis + fn(y) for x, y in moves)
            ).rstrip()

        dot = b4.geometry(xy)
        assert np.array_equal(b4.anchors(dot) * 4, xy)
        for key, rep in zip(
            codes,
            [
                g,
                spell(lambda x: f"{x:+d}", ""),
                spell(unary),
                spell(b4.delta, ""),
                dot,
                spell(b4.number, axis=","),
            ],
        ):
            codes[key].append(w + "\t" + rep)
    costs = []
    for name, lines in codes.items():
        s = b4.HEADER + "\n".join(lines) + "\n"
        costs.append([k, name, len(s), len(enc.encode_ordinary(s))])
        if name == "dot":
            text = s
    dest = here / "scores" / f"{k}.brush"
    dest.write_text(text)
    img = tsv.image(dest.read_text())
    save(dest.with_suffix(".png"), img)
    ink = cv2.resize(
        coverage(here.parents[1] / f"{k}-input.png"),
        (960, 960),
        interpolation=cv2.INTER_AREA,
    )
    ref = 1 - cv2.imread(str(src.with_suffix(".png")), 0).astype(float) / 255
    out = 1 - img[:, :, 0].astype(float) / 255
    assert np.array_equal(tsv.image(old), cv2.imread(str(src.with_suffix(".png"))))
    result = [
        k,
        len(dense),
        n3,
        over,
        n4,
        *counts,
        dice(ink, ref),
        dice(ink, out),
        dice(ref, out),
        len(text),
        len(enc.encode_ordinary(text)),
        len(enc.encode_ordinary(old)),
    ]
    print(result, flush=True)
    return result, costs


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor

    (here / "scores").mkdir(exist_ok=True)
    with ProcessPoolExecutor(6) as p:
        rows = list(
            p.map(
                run, [f.stem for f in sorted((here.parent / "smooth").glob("*.brush"))]
            )
        )
    with (here / "metrics.csv").open("w") as f:
        t = csv.writer(f)
        t.writerow(
            "id paths B3_widths B3_over_geometry B4_widths constant ramp peak dice_B3 dice_B4 overlap bytes tokens B3_tokens".split()
        )
        t.writerows(x for x, _ in rows)
    with (here / "codecs.csv").open("w") as f:
        t = csv.writer(f)
        t.writerow(["id", "encoding", "bytes", "tokens"])
        t.writerows(x for _, group in rows for x in group)
