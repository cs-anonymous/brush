"""Run from src/brush after benchmark.py."""

import csv
import argparse
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import cv2
from benchmark import load, metrics, tokens, sources, write_csv
from brush import save
import tsv
import fit_pen

OUT = Path("results-tsv")
PREVIOUS = {
    r["name"]: r for r in csv.DictReader(open("results/metrics.csv")) if r["selected"]
}
LEVELS = [
    (1, 1.4),
    (2, 0.88),
    (2, 0.63),
    (3, 0.45),
    (4, 0.31),
    (6, 0.21),
    (8, 0.155),
    (12, 0.10),
    (16, 0.075),
    (24, 0.048),
    (40, 0.028),
    (64, 0.018),
    (80, 0.012),
    (128, 0.008),
]


def meets(row):
    return row["ssim"] >= 0.995 and row["ink_dice"] >= 0.98


def run(item):
    cv2.setNumThreads(1)
    file, name = item
    folder = OUT / name
    folder.mkdir(parents=True, exist_ok=True)
    art = file.suffix == ".svg"
    if art:
        from import_art import read_art, encode

        paths, defs, ref, count = read_art(file)
        base = dict(
            name=name,
            kind="art",
            paths=len(paths),
            source_tokens=tokens(file.read_text()),
            source_points=count,
        )
        levels = [
            (1, 1),
            (2, 0.7),
            (3, 0.45),
            (4, 0.31),
            (6, 0.21),
            (8, 0.15),
            (12, 0.1),
            (16, 0.07),
            (24, 0.045),
            (40, 0.025),
        ]
    else:
        model, paths, raw = load(file)
        old = PREVIOUS[name]
        ref = cv2.imread(f"results/{name}/source.png")[:, :, ::-1].copy()
        base = dict(
            name=name,
            kind=file.suffix[1:],
            paths=len(paths),
            source_tokens=tokens(raw),
            source_points=int(old["source_points"]),
            b1_packed=int(old["tokens"]),
            b1_edit=int(old["edit_tokens"]),
            b1_points=int(old["knots"]),
        )
        levels = sorted(
            LEVELS
            + [
                (2, 0.75),
                (2, 0.55),
                (3, 0.38),
                (4, 0.27),
                (5, 0.235),
                (7, 0.18),
                (10, 0.125),
                (16, 0.085),
                (20, 0.06),
                (30, 0.035),
            ],
            key=lambda v: -v[1],
        )
    save(folder / "source.png", ref)
    trials = []
    # Coarse sweep, then explore the tolerance/quantization tradeoff locally.
    more = False
    tests = [(g, tol, True) for g, tol in levels]
    for g, tol, prune in tests:
        if art:
            text, n = encode(paths, defs, g, tol)
        else:
            text, n = fit_pen.encode(paths, g, tol, tokens, prune)
        rec = tsv.image(text)
        row = dict(
            **base,
            grid=g,
            tolerance=tol,
            prune=int(prune and not art),
            points=n,
            tsv_bytes=len(text.encode()),
            tokens=tokens(text),
            **metrics(ref, rec),
        )
        trials.append((row, text, rec))
        if not more and (
            sum(meets(x) for x, _, _ in trials) >= 2 or len(trials) == len(levels)
        ):
            more = True
            best = next((r for r, _, _ in trials if meets(r)), trials[-1][0])
            g0, t0 = best["grid"], best["tolerance"]
            del tests[len(trials) :]
            for mul in [1, 1.18, 1.4, 1.65]:
                for factor in [1, 1.7, 3] if not art else [1, 1.5, 2.5, 4]:
                    for flag in [True, False] if not art else [True]:
                        val = (round(g0 * mul), round(t0 * factor, 5), flag)
                        if val not in tests:
                            tests.append(val)
    chosen, text, rec = min(
        trials,
        key=lambda t: (
            not meets(t[0]),
            t[0]["tokens"] if meets(t[0]) else -t[0]["ink_dice"],
        ),
    )
    chosen["selected"] = 1
    (folder / "score.tsv").write_text(text)
    save(folder / "rebuild.png", rec)
    print(name, chosen, flush=True)
    return [x for x, t, r in trials]


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("subset", choices=["art", "pen"])
    args = cli.parse_args()
    files = (
        [(f, f.stem) for f in sorted(Path("samples/art").glob("*.svg"))]
        if args.subset == "art"
        else list(sources(Path("samples")))
    )
    with ProcessPoolExecutor(max_workers=8) as pool:
        rows = [r for batch in pool.map(run, files) for r in batch]
    write_csv(OUT / (args.subset + ".csv"), rows)
