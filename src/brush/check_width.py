"""Decode both compression targets, check width profiles and summarize paired views."""

import json
import sys
from pathlib import Path
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np
from compress_brush import draw, TOKENIZER
import tsv


def verify(job):
    root, r = job
    stem = r["stem"]
    ref = cv2.imread(str(root / (stem + ".png")), 0)
    assert cv2.imread(str(root / (stem + ".jpg")), 0).shape == ref.shape == (384, 384)
    profiles = None
    for mode, suffix in [("raw", ".raw.brush"), ("90", ".90.brush"), ("95", ".brush")]:
        text = (root / (stem + suffix)).read_text()
        g, _, rows, _ = tsv.parse(text)
        assert len(rows) == r["paths"]
        widths = [row["W"] for row in rows]
        if profiles is None:
            profiles = widths
        assert profiles == widths
        assert sum(len(tsv.anchors(row, g)) for row in rows) == r[mode]["points"]
        assert len(TOKENIZER.encode_ordinary(text)) == r[mode]["tokens"]
        a, b = 255 - ref, 255 - draw(text)
        dice = 2 * np.minimum(a, b).sum() / (a.sum() + b.sum())
        assert abs(dice - r[mode]["dice"]) < 1e-8
        assert dice >= (1 if mode == "raw" else int(mode) / 100)


def main(root):
    rows = list(map(json.loads, (root / "pairs.jsonl").read_text().splitlines()))
    groups = {}
    for r in rows:
        assert groups.setdefault(r["key"], r["split"]) == r["split"]
    assert len(groups) * 2 == len(rows) == len({r["stem"] for r in rows})
    with ProcessPoolExecutor(6) as pool:
        list(pool.map(verify, [(root, r) for r in rows]))
    print(Counter(groups.values()))
    for mode in ["raw", "90", "95"]:
        print(
            mode,
            *(sum(r[mode][k] for r in rows) for k in ("points", "tokens")),
            np.mean([r[mode]["dice"] for r in rows]),
            sum(r[mode]["tokens"] == r["raw"]["tokens"] for r in rows)
        )
    panels = []
    for source in ["cat", "face", "flower"]:
        pair = [r for r in rows if r["source"] == source and r["split"] == "test"]
        a, b = pair[:2]
        assert a["key"] == b["key"]
        panels.append(
            np.hstack(
                [cv2.imread(str(root / (r["stem"] + ".png")), 0) for r in [a, b]]
                + [draw((root / b["90"]["target"]).read_text())]
            )
        )
    cv2.imwrite(
        str(root / "preview.png"),
        cv2.resize(np.vstack(panels), (810, 810), interpolation=cv2.INTER_AREA),
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
