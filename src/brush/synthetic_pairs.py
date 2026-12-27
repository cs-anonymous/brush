"""Generate black-pen recognition pairs from Quick Draw simplified NDJSON and curves."""

import argparse
import json
from pathlib import Path
import subprocess
import cv2
import numpy as np

import tsv
from brush import render

BASE = "https://storage.googleapis.com/quickdraw_dataset/full/simplified/"
NOTICE = """Quick Draw Dataset, Google, Inc. and Quick, Draw! contributors.
https://github.com/googlecreativelab/quickdraw-dataset
Creative Commons Attribution 4.0 https://creativecommons.org/licenses/by/4.0/
Changes: normalized simplified strokes, synthetic widths and spline rendering,
grayscale JPEG degradation. The curves category is procedural.
"""


def drawings(name, count, root):
    if name == "curves":
        for i in range(count):
            rng = np.random.default_rng(i)
            paths = []
            for _ in range(rng.integers(3, 10)):
                x = rng.uniform(240, 720)
                pts = np.column_stack(
                    [
                        x + np.cumsum(rng.normal(0, 80, 6)),
                        np.linspace(rng.integers(65, 260), rng.integers(690, 900), 6),
                    ]
                )
                paths.append(pts.clip(40, 920))
            yield str(i), paths
        return
    file = root / (name + ".ndjson")
    if not file.exists():
        size = max(262144, 2048 * count)
        subprocess.run(
            [
                "curl",
                "-fsSL",
                "--range",
                f"0-{size-1}",
                BASE + file.name,
                "-o",
                str(file),
            ],
            check=True,
        )
    with file.open() as f:
        for _ in range(count):
            obj = json.loads(f.readline())
            paths = [np.column_stack(s) for s in obj["drawing"]]
            pts = np.vstack(paths)
            center = (pts.max(0) + pts.min(0)) / 2
            yield obj["key_id"], [(p - center) * 3.25 + 480 for p in paths]


def encode(paths, rng):
    rows = []
    for pts in paths:
        pts = np.rint(pts).astype(int)
        if len(pts) >= 2 and tuple(pts[0]) > tuple(pts[-1]):
            pts = pts[::-1]
        width = int(rng.integers(5, 13))
        w = str(width) if len(pts) < 3 else f"~ 0:2 500:{width} 1000:2"
        rows.append(dict(G=" ".join(map(tsv.pair, pts)), W=w))
    rows.sort(key=lambda r: tsv.point(r["G"].split()[0])[::-1])
    return tsv.score(1, 1, rows)


def generate(root, count):
    root.mkdir(parents=True, exist_ok=True)
    (root / "NOTICE.txt").write_text(NOTICE)
    with (root / "pairs.jsonl").open("w") as out:
        for name in ("cat", "face", "flower", "curves"):
            for key, paths in drawings(name, count, root):
                seed = int(key)
                rng = np.random.default_rng(seed)
                bucket = np.random.default_rng([seed, 123]).integers(10)
                split = (
                    "test" if bucket == 0 else "validation" if bucket == 1 else "train"
                )
                folder = root / split
                folder.mkdir(exist_ok=True)
                stem = f"{name}-{key}"
                code = encode(paths, rng)
                (folder / (stem + ".brush")).write_text(code)
                g, s, rows, _ = tsv.parse(code)
                assert len(rows) == len(paths)
                clean = render((tsv.pen(r, g, s) for r in rows), side=384)[:, :, 0]
                noisy = cv2.GaussianBlur(clean, (5, 5), rng.uniform(0.3, 1.15))
                noisy = (
                    (noisy * 0.94 + rng.normal(4, 4, clean.shape))
                    .clip(0, 255)
                    .astype(np.uint8)
                )
                for suffix, img in [("png", clean), ("jpg", noisy)]:
                    file = folder / (stem + "." + suffix)
                    if not cv2.imwrite(
                        str(file),
                        img,
                        [cv2.IMWRITE_JPEG_QUALITY, int(rng.integers(40, 86))],
                    ):
                        raise OSError(file)
                    print(
                        json.dumps(
                            dict(
                                image=str(file.relative_to(root)),
                                target=f"{split}/{stem}.brush",
                                source=name,
                                key=key,
                                split=split,
                                paths=len(paths),
                            )
                        ),
                        file=out,
                    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--count", type=int, default=100)
    args = parser.parse_args()
    generate(args.root, args.count)
