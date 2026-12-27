"""Produce B2 and frozen B6A files from matched VMV polylines."""

import os
import sys
import time
import json
import traceback
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from collect import out

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import cv2
import numpy as np

strokes = Path(__file__).resolve().parents[1] / "line-art/strokes"
sys.path[:0] = list(
    map(str, [strokes, strokes / "compact", strokes / "compact/b6/pressure"])
)
import optimize  # noqa: E402
import alpha  # noqa: E402
import fit  # noqa: E402
import experiment  # noqa: E402
import export  # noqa: E402
from experiment import tsv, b3, b6, coverage  # noqa: E402

optimize.gentle = True


def compact(text):
    rows = []
    for row in tsv.parse(text)[2]:
        g = fit.fit(row, 1.45, 0.49, 0.22).split("\t")[1]
        p = (b3.anchors(g) * 4).astype(int)
        w = experiment.widths(*experiment.fit(*experiment.reference(row), len(p)), 32)
        rows.append(w + "\t" + b6.geometry(b6.split(p, 26), 26))
    return b6.header(26) + "\n".join(rows) + "\n"


def run(src):
    try:
        d = src.parent
        t = time.time()
        data = json.loads(src.read_text())
        ink = coverage(d / "line.png")
        score, dense, _ = max(
            (export.candidate(data, ink, flag) for flag in [False, True]),
            key=lambda x: x[0],
        )
        (d / "dense.brush").write_text(dense)
        initial = compact(dense)
        ref = cv2.resize(ink, (960, 960), interpolation=cv2.INTER_AREA)
        text = alpha.convert(optimize.refine(initial, ref))
        expanded = alpha.convert(text, True)
        assert alpha.convert(expanded) == text
        final = tsv.image(expanded)[:, :, 0]
        (d / "final.brush").write_text(text)
        y = 1 - final.astype(float) / 255
        dice = 2 * np.minimum(ref, y).sum() / (ref.sum() + y.sum())
        assert len(data["paths"]) == len(text.splitlines()) - 2
        meta = dict(
            strokes=len(data["paths"]),
            denseDice=score,
            dice=dice,
            tokens=len(experiment.enc.encode(text)),
        )
        (d / "metrics.tmp").write_text(json.dumps(meta))
        (d / "metrics.tmp").replace(d / "metrics.json")
        print("done", d.name, round(time.time() - t, 2), meta, flush=True)
    except Exception:
        print("error", src, traceback.format_exc(), flush=True)


if __name__ == "__main__":
    seen = set()
    with ProcessPoolExecutor(5) as pool:
        while True:
            todo = set(out.glob("*/paths.json")) - seen
            for f in sorted(todo):
                if not (f.parent / "metrics.json").exists():
                    pool.submit(run, f)
            seen.update(todo)
            if "--watch" not in sys.argv or len(seen) >= len(
                list(out.glob("*/info.json"))
            ):
                break
            time.sleep(3)
