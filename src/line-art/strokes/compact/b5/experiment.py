"""Compare B4 and B5 on the same matched paths and width envelopes."""

import sys
import csv
from pathlib import Path
import numpy as np
import cv2
import tiktoken

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root.parents[3] / "brush"))
import b4  # noqa: E402
import b5  # noqa: E402
import tsv  # noqa: E402
from brush import save  # noqa: E402

enc = tiktoken.get_encoding("o200k_base")


def tokens(s):
    return len(enc.encode_ordinary(s))


def convert(src):
    old = src.read_text()
    rows = []
    prev = curr = long = 0
    for row in old.splitlines()[2:]:
        w, g = row.split("\t")
        p = (b4.anchors(g) * 4).astype(int)
        q = b5.split(p)
        long += int((np.linalg.norm(np.diff(p, axis=0), axis=1) > 78).sum())
        prev += len(p)
        curr += len(q)
        code = b5.geometry(q)
        assert np.array_equal(b5.anchors(code) * 4, q)
        rows.append(w.replace(" ", ",") + "\t" + code)
    text = b5.HEADER + "\n".join(rows) + "\n"
    assert " " not in text and "+++" not in text
    dest = root / "scores" / src.name
    dest.write_text(text)
    img = tsv.image(dest.read_text())
    save(dest.with_suffix(".png"), img)
    a = 255 - cv2.imread(str(src.with_suffix(".png")), 0)
    b = 255 - img[:, :, 0]
    dice = 2 * np.minimum(a, b).sum() / (a.sum() + b.sum())
    return [
        src.stem,
        len(rows),
        prev,
        long,
        curr,
        len(old),
        len(text),
        tokens(old),
        tokens(text),
        round(float(dice), 6),
    ]


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(5) as pool:
        data = list(
            pool.map(convert, sorted((root.parent / "b4/scores").glob("*.brush")))
        )
    with (root / "metrics.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(
            "id paths B4_points long_steps B5_points B4_bytes B5_bytes B4_tokens B5_tokens dice_vs_B4".split()
        )
        writer.writerows(data)
    print(np.sum([r[1:-1] for r in data], axis=0))
    print(np.mean([r[-1] for r in data]))
