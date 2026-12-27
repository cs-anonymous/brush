"""Create variable-width B2 labels from Quick Draw raw trajectories."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import tiktoken

import tsv
from brush import render
from synthetic_pairs import BASE, NOTICE

TOKENIZER = tiktoken.get_encoding("o200k_base")


def normalize(strokes):
    paths = [np.column_stack(s[:2]) for s in strokes]
    pts = np.vstack(paths)
    center = (pts.min(0) + pts.max(0)) / 2
    scale = 820 / max(1, np.ptp(pts, axis=0).max())
    result = []
    for path in paths:
        p = np.rint((path - center) * scale + 480).astype(np.int32)
        p = p[np.r_[True, np.any(np.diff(p, axis=0), axis=1)]]
        result.append(p[::-1].copy() if tuple(p[0]) > tuple(p[-1]) else p)
    return sorted(result, key=lambda p: tuple(p[0, ::-1]))


def width(p, rng):
    base = int(rng.integers(6, 16))
    if len(p) == 1 or rng.random() < 0.1:
        return str(base)
    a, b = rng.integers(130, 430), rng.integers(570, 880)
    shape = rng.choice(
        [
            [0.2, 1, 0.8, 0.1],
            [1, 0.9, 0.5, 0.1],
            [0.15, 0.55, 1, 0.85],
            [0.5, 1, 0.3, 0.65],
        ]
    )
    return "~ " + " ".join(
        f"{x}:{max(1,round(base*y))}" for x, y in zip([0, a, b, 1000], shape)
    )


def score(paths, widths):
    return tsv.score(
        1, 1, [dict(W=w, G=" ".join(map(tsv.pair, p))) for p, w in zip(paths, widths)]
    )


def draw(code):
    grid, scale, rows, _ = tsv.parse(code)
    return render((tsv.pen(row, grid, scale) for row in rows), side=384)[:, :, 0]


def simplify(p, tol):
    if len(p) <= 2:
        return p
    q = cv2.approxPolyDP(p, tol, False).reshape(-1, 2)
    if not np.array_equal(q[0], p[0]) or not np.array_equal(q[-1], p[-1]) or len(q) < 2:
        return p
    return q


def generate(job):
    root, name, obj, variant = job
    key = int(obj["key_id"])
    rng = np.random.default_rng([key, variant, 721])
    bucket = np.random.default_rng([key, 123]).integers(10)
    split = "test" if bucket == 0 else "validation" if bucket == 1 else "train"
    stem = f"{split}/{name}-{key}-{variant}"

    def write(suffix, code):
        (root / (stem + suffix)).write_text(code)
        return stem + suffix

    paths = normalize(obj["drawing"])
    widths = [width(p, rng) for p in paths]
    raw = score(paths, widths)
    ref = draw(raw)
    if not cv2.imwrite(str(root / (stem + ".png")), ref):
        raise OSError(stem)
    noisy = cv2.GaussianBlur(ref, (5, 5), rng.uniform(0.3, 1.0))
    noisy = np.clip(noisy * 0.94 + rng.normal(4, 4, ref.shape), 0, 255).astype(np.uint8)
    if not cv2.imwrite(
        str(root / (stem + ".jpg")), noisy, [cv2.IMWRITE_JPEG_QUALITY, 65]
    ):
        raise OSError(stem)

    def record(ps, code, dice):
        return dict(
            tokens=len(TOKENIZER.encode_ordinary(code)),
            points=sum(map(len, ps)),
            dice=float(dice),
        )

    origin = record(paths, raw, 1)
    candidates = [(origin, raw)]
    for tol in (10, 6, 4, 2.5, 1.5, 1, 0.7, 0.5, 0.3, 0.15):
        ps = [simplify(p, tol) for p in paths]
        code = score(ps, widths)
        a, b = 255 - ref, 255 - draw(code)
        dice = 2 * np.minimum(a, b).sum() / (a.sum() + b.sum())
        candidates.append((record(ps, code, dice), code))
        if dice >= 0.95:
            break
    result = dict(
        stem=stem,
        split=split,
        source=name,
        key=str(key),
        variant=variant,
        paths=len(paths),
        variable=sum(w.startswith("~") for w in widths),
        raw=origin,
    )
    write(".raw.brush", raw)
    for threshold, suffix in [(90, ".90.brush"), (95, ".brush")]:
        info, code = min(
            (x for x in candidates if x[0]["dice"] >= threshold / 100),
            key=lambda x: x[0]["tokens"],
        )
        result[str(threshold)] = dict(info, target=write(suffix, code))
    return result


def jobs(root, count):
    for name in ("cat", "face", "flower"):
        with (root / (name + ".ndjson")).open() as f:
            for _ in range(count):
                obj = json.loads(next(f))
                for v in range(2):
                    yield root, name, obj, v


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--count", type=int, default=100)
    p.add_argument("--workers", type=int, default=6)
    args = p.parse_args()
    root = args.root
    for split in ["train", "validation", "test"]:
        (root / split).mkdir(parents=True, exist_ok=True)
    (root / "NOTICE.txt").write_text(
        NOTICE.replace("simplified", "raw").split("The curves")[0]
        + "\nSource: "
        + BASE.replace("simplified", "raw")
        + "\nGeometry compressed at two overlap thresholds.\n"
    )
    with ProcessPoolExecutor(args.workers) as pool, (root / "pairs.jsonl").open(
        "w"
    ) as f:
        for row in pool.map(generate, jobs(root, args.count)):
            print(json.dumps(row), file=f, flush=True)
