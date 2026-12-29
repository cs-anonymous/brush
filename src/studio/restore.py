"""Adapter for the frozen Restore run. No changes to the original line fitter."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

import cv2
import numpy as np

from . import BUILD, ROOT

EXTRACT = ROOT / "src/extract"
GALLERY = ROOT / "build/brush-gallery"


def from_vmv(path: Path, line: np.ndarray) -> tuple[str, bytes]:
    """Use the existing full-detail settings everywhere, with no hand-marked eye windows."""
    sys.path.insert(0, str(EXTRACT))
    import brush_budget
    import brush_gauss as gauss
    import brush_restore as restore

    brush_budget.centers["full"] = ()
    ref = line / 255.0
    direct = gauss.Fit(list(gauss.initial(path)), ref)
    direct.optimize(75)
    f = gauss.Fit(list(gauss.normalize(direct)), ref)
    f.polish(0.32, 1)
    f = gauss.Fit(list(gauss.decode(*gauss.encode(f.paths()))), ref)
    f.render()
    raw = list(restore.split(f.paths(), f.gain, 8, defer=True))
    options = restore.proposals(raw, ref, strict=False)
    config, last = restore.settings["9246148"]
    fit, gaps, seq = restore.recover("full", raw, options, ref, *config)
    paths, gaps = restore.unpack(*restore.pack(fit.paths(), gaps))
    g = restore.MaskedFit(paths, ref, gaps)
    g.render()
    final, gaps, _ = restore.finish("full", g, gaps, seq, *last)
    payload = restore.pack(final.paths(), gaps)
    assert restore.pack(*restore.unpack(*payload)) == payload
    print("Full", len(final.layout), "ink Dice", round(final.score(), 5), flush=True)
    return payload


def prepared(key: str):
    dest = BUILD / "ink" / key
    dest.mkdir(exist_ok=True, parents=True)
    brush = dest / "ink.brush"
    style = dest / "ink.paint"
    meta = dest / "sha256"
    if meta.exists():
        if (
            meta.read_text()
            != hashlib.sha256(brush.read_bytes() + style.read_bytes()).hexdigest()
        ):
            raise ValueError(f"Frozen ink changed for {key}")
        return
    t = time.monotonic()
    folder = ROOT / "build/brush-light" / key
    text, paint = from_vmv(
        folder / "final.brush", cv2.imread(str(folder / "line.png"), 0)
    )
    brush.write_text(text)
    style.write_bytes(paint)
    meta.write_text(hashlib.sha256(brush.read_bytes() + style.read_bytes()).hexdigest())
    print(key, "complete", round(time.monotonic() - t, 2), flush=True)


def main():
    from concurrent.futures import ProcessPoolExecutor

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    keys = [str(r["id"]) for r in json.loads((GALLERY / "manifest.json").read_text())]
    if not set(args.ids) <= set(keys):
        parser.error("Unknown gallery ID")
    with ProcessPoolExecutor(args.jobs) as pool:
        for k, f in [(k, pool.submit(prepared, k)) for k in args.ids or keys]:
            try:
                f.result()
            except Exception:
                import traceback

                print("FAILED", k)
                traceback.print_exc()
                raise


if __name__ == "__main__":
    main()
