"""Compare the 20/26 letter B6 variants with the same variable-width fit."""

import csv
from pathlib import Path
import sys
import cv2
import numpy as np
import tiktoken
from scipy.ndimage import gaussian_filter1d, median_filter
from scipy.interpolate import PchipInterpolator
from scipy.signal import find_peaks

root = Path(__file__).resolve().parent
sys.path[:0] = [str(root.parents[3] / "brush"), str(root.parents[1])]
import b3  # noqa: E402
import b4  # noqa: E402
import b6  # noqa: E402
import tsv  # noqa: E402
from brush import save  # noqa: E402
from ink_coverage import coverage  # noqa: E402

enc = tiktoken.get_encoding("o200k_base")
u = np.arange(101)


def reference(row):
    d = b3.arclength(tsv.anchors(row, 8))
    raw = np.fromstring(row["W"], sep=" ") / 16
    # Remove isolated spikes before resampling, smooth in physical units.
    raw = median_filter(raw, 5, mode="nearest")
    y = np.interp(u * d[-1] / 100, d, raw)
    return gaussian_filter1d(
        y, np.clip(145 / max(1, d[-1]), 1.25, 7), mode="nearest"
    ), d[-1]


def fit(y, length, n):
    med = np.median(y)
    cap = min(7, n, 2 + int(length // 8))
    if cap < 2 or length < 3 or np.max(abs(y - med)) < 0.07 + 0.025 * med:
        return [0], [med]
    gap = int(np.clip(np.ceil(350 / length), 5, 30))
    peaks = []
    for sign in (1, -1):
        ix, prop = find_peaks(y * sign, prominence=0.09 + 0.055 * med)
        peaks.extend(zip(prop["prominences"], ix))
    keep = [0, 100]
    for _, i in sorted(peaks, reverse=True):
        if len(keep) >= cap:
            break
        if min(abs(i - j) for j in keep) >= gap:
            keep.append(i)
    # Add shoulders only for a substantial remaining interpolation error.
    while len(keep) < cap:
        keep.sort()
        e = abs(y - PchipInterpolator(keep, y[keep])(u))
        for j in keep:
            e[abs(u - j) < gap] = 0
        i = e.argmax()
        if e[i] < 0.13 + 0.08 * med:
            break
        keep.append(i)
    keep.sort()
    if len(keep) == 2 and abs(y[0] - y[-1]) < 0.07 + 0.025 * med:
        return [0], [med]
    return keep, y[keep]


def widths(t, v, scale):
    values = np.maximum(1, np.rint(np.array(v) * scale)).astype(int)
    return ",".join(f"{x}:{w}" if 0 < x < 100 else str(w) for x, w in zip(t, values))


def evaluate(w, scale):
    t, v = b3.profile(w.replace(",", " "), scale)
    return np.full(101, v[0]) if len(v) == 1 else PchipInterpolator(t, v)(u / 100)


def run(k):
    src = root.parent / "b4/scores" / f"{k}.brush"
    dense = tsv.parse((root.parents[1] / f"{k}.brush").read_text())[2]
    result = {20: [], 26: []}
    error = np.zeros(3)
    total = 0
    valley = multi = 0
    for row, s in zip(dense, src.read_text().splitlines()[2:], strict=True):
        old, g = s.split("\t")
        p = (b4.anchors(g) * 4).astype(int)
        y, length = reference(row)
        t, v = fit(y, length, len(p))
        w = widths(t, v, 32)
        values = np.array(
            [evaluate(old, 8), evaluate(widths(t, v, 8), 8), evaluate(w, 32)]
        )
        error += np.abs(values - y).mean(axis=1)
        total += len(t)
        a = np.rint(np.array(v) * 32)
        valley += int(np.any((a[1:-1] < a[:-2]) & (a[1:-1] < a[2:])))
        multi += int(len(t) > 3)
        for base in result:
            q = b6.split(p, base)
            code = b6.geometry(q, base)
            assert np.array_equal(b6.anchors(*code.split("\t"), base) * 4, q)
            result[base].append(w + "\t" + code)
    ink = cv2.resize(
        coverage(root.parents[1] / f"{k}-input.png"),
        (960, 960),
        interpolation=cv2.INTER_AREA,
    )

    def dice(img):
        b = 1 - img.astype(float) / 255
        return round(float(2 * np.minimum(ink, b).sum() / (ink.sum() + b.sum())), 6)

    olddice = dice(cv2.imread(str(root.parent / f"b5/scores/{k}.png"), 0))
    stats = []
    for base, lines in result.items():
        text = b6.header(base) + "\n".join(lines) + "\n"
        out = root / ("scores" if base == 26 else "base20") / src.name
        out.write_text(text)
        img = tsv.image(out.read_text())
        save(out.with_suffix(".png"), img)
        count = sum(len(b6.anchors(*r.split("\t")[1:], base)) for r in lines)
        stats.append(
            [
                k,
                base,
                len(lines),
                count,
                total,
                multi,
                valley,
                *np.round(error / len(lines), 6),
                len(text),
                len(enc.encode_ordinary(text)),
                olddice,
                dice(img[:, :, 0]),
            ]
        )
    print(stats, flush=True)
    return stats


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(6) as pool:
        data = list(
            pool.map(
                run, sorted(p.stem for p in (root.parent / "b4/scores").glob("*.brush"))
            )
        )
    with (root / "metrics.csv").open("w") as f:
        w = csv.writer(f)
        w.writerow(
            "id base strokes points width_values over3 valleys mae_b5 mae_8 mae_32 bytes tokens dice_b5 dice_b6".split()
        )
        w.writerows(r for group in data for r in group)
