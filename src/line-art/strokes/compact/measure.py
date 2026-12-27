"""Round-trip B3, compare identical centers under alternative encodings."""

import csv
import gzip
import sys
import cv2
import numpy as np
import tiktoken
from fit import b3, tsv, root

sys.path.insert(0, str(root.parent))
from ink_coverage import coverage  # noqa: E402

tokenizer = tiktoken.get_encoding("o200k_base")


def dice(a, b):
    return round(float(2 * np.minimum(a, b).sum() / (a.sum() + b.sum())), 5)


def codes(s):
    variants = {k: [] for k in ["absolute", "signed", "axis", "letters"]}
    for line in s.splitlines()[2:]:
        w, g = line.split("\t")
        a = (b3.anchors(g) * 4).astype(int)
        assert b3.geometry(a) == g
        first = tsv.pair(a[0])
        d = np.diff(a, axis=0)

        def axis(x, y):
            if x == 0:
                return f"v{y}"
            if y == 0:
                return f"h{x}"
            return f"{x:+d}{y:+d}"

        for name, rep in zip(
            variants,
            [
                " ".join(map(tsv.pair, a)),
                first + " " + "".join(f"{x:+d}{y:+d}" for x, y in d),
                first + " " + "".join(axis(x, y) for x, y in d),
                g,
            ],
        ):
            variants[name].append(w + "\t" + rep.rstrip())
    for name, rows in variants.items():
        text = b3.HEADER + "\n".join(rows) + "\n"
        if name == "letters":
            assert text == s
        yield name, text


def cost(txt):
    return dict(
        bytes=len(txt.encode()),
        tokens=len(tokenizer.encode_ordinary(txt)),
        gzip=len(gzip.compress(txt.encode(), mtime=0)),
    )


def turning(xy):
    d = b3.arclength(xy)
    if d[-1] < 2:
        return 0
    t = np.arange(0, d[-1] + 1e-7)
    p = np.column_stack([np.interp(t, d, c) for c in xy.T])
    dirs = np.diff(p, axis=0)
    angles = np.unwrap(np.arctan2(dirs[:, 1], dirs[:, 0]))
    return np.abs(np.diff(angles)).sum()


def compare(k):
    src = root.parent / f"{k}.brush"
    old = src.read_text()
    rows = tsv.parse(old)[2]
    pts = [tsv.anchors(r, 8) for r in rows]
    turn = sum(map(turning, pts))
    n = sum(map(len, pts))
    img = root.parent / f"{k}-input.png"
    ink = cv2.resize(coverage(img), (960, 960), interpolation=cv2.INTER_AREA)
    base = 1 - cv2.imread(str(root.parent / f"{k}-render.png"), 0).astype(float) / 255
    output = []
    table = []
    for mode in ["fine", "smooth"]:
        file = root / mode / f"{k}.brush"
        text = file.read_text()
        assert len(text.splitlines()) == len(rows) + 2
        decoded = list(b3.decode(text))
        assert len(decoded) == len(pts)
        for orig, (_, p) in zip(pts, decoded):
            assert np.isfinite(p).all() and np.all(p[:, 2] > 0)
            assert np.max(np.abs(orig[[0, -1]] - p[[0, -1], :2])) <= 0.126
        img2 = tsv.image(text)
        assert np.array_equal(img2, cv2.imread(str(file.with_suffix(".png"))))
        rendered = 1 - img2[:, :, 0].astype(float) / 255
        knots = [line.split("\t") for line in text.splitlines()[2:]]
        widths = [len(w.split()) for w, g in knots]
        points = sum(len(b3.anchors(g)) for w, g in knots)
        for name, rep in codes(text):
            c = cost(rep)
            table.append(dict(id=k, mode=mode, codec=name, **c))
        output.append(
            dict(
                id=k,
                mode=mode,
                strokes=len(pts),
                input_png=img.stat().st_size,
                old_points=n,
                points=points,
                width_knots=sum(widths),
                variable=sum(x > 1 for x in widths),
                **c,
                base_dice=dice(base, ink),
                input_dice=dice(rendered, ink),
                baseline_overlap=dice(rendered, base),
                turn_ratio=round(sum(turning(p[:, :2]) for _, p in decoded) / turn, 4),
            )
        )
    table.append(dict(id=k, mode="dense", codec="absolute", **cost(old)))
    print(
        k,
        [
            (
                r["mode"],
                r["points"],
                r["baseline_overlap"],
                r["input_dice"],
                r["turn_ratio"],
            )
            for r in output
        ],
        flush=True,
    )
    return output, table


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(max_workers=6) as pool:
        results = list(
            pool.map(compare, [f.stem for f in sorted(root.parent.glob("*.brush"))])
        )
    for name, data in zip(["metrics", "codecs"], zip(*results)):
        rows = sum(data, [])
        with (root / (name + ".csv")).open("w") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
