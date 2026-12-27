"""Validate paired views and count skeleton fragments on the clean test split."""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
import lineart
import tsv


def check(root):
    views = defaultdict(set)
    partitions = {}
    counts = Counter()
    results = defaultdict(Counter)
    samples = {}
    for row in map(json.loads, (root / "pairs.jsonl").read_text().splitlines()):
        img = root / row["image"]
        label = root / row["target"]
        source = row["source"]
        uid = (source, row["key"])
        assert img.with_suffix(".brush") == label
        assert partitions.setdefault(uid, row["split"]) == row["split"]
        views[uid].add(img.suffix)
        image = cv2.imread(str(img), 0)
        assert image.shape == (384, 384) and image.min() < 128
        if img.suffix != ".png":
            continue
        counts[row["split"]] += 1
        assert len(tsv.parse(label.read_text())[2]) == row["paths"]
        if row["split"] != "test":
            continue
        samples.setdefault(
            source, np.hstack([image, cv2.imread(str(img.with_suffix(".jpg")), 0)])
        )
        traced = sum(
            1 for _ in lineart.paths(np.where(image < 128, 0, 255).astype(np.uint8))
        )
        results[source].update(images=1, paths=row["paths"], fragments=traced)
    assert (
        all(v == {".jpg", ".png"} for v in views.values())
        and len(views) == counts.total()
    )
    print(counts, dict(results), sum(results.values(), Counter()))
    cv2.imwrite(
        str(root / "preview.png"),
        cv2.resize(
            np.vstack(list(samples.values())), (384, 768), interpolation=cv2.INTER_AREA
        ),
    )


if __name__ == "__main__":
    check(Path(sys.argv[1]))
