"""Convert Wacom round-pen strokes directly to black B2 and compare tracing."""

import argparse
import csv
from pathlib import Path

import numpy as np

from benchmark import load, metrics, sources, tokens
from brush import render, save
import fit_pen
import lineart
import tsv


def convert(file, folder, compare):
    model, paths, _ = load(file)
    black = [("000000ff", path) for _, path in paths]
    # Fit before rendering. No image or skeleton participates in this conversion.
    score, _ = fit_pen.encode(black, 3, 0.45, tokens)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "score.tsv").write_text(score)
    count = len(model.strokes)
    if len(tsv.parse(score)[2]) != count or score.splitlines()[1] not in (
        "**W\t**G",
        "**G",
    ):
        raise ValueError("Expected one black pen row per source stroke")
    ref = render(black)
    save(folder / "source.png", ref)
    result = dict(name=folder.name, source_strokes=count)
    variants = {"native": score}
    if compare:
        mask = np.where(ref[:, :, 0] < 128, 0, 255).astype(np.uint8)
        variants["traced"] = lineart.encode(mask, 0.55)
        (folder / "traced.tsv").write_text(variants["traced"])
    for name, text in variants.items():
        rec = tsv.image(text)
        save(folder / (name + ".png"), rec)
        result[name + "_rows"] = len(text.splitlines()) - 2
        result[name + "_tokens"] = tokens(text)
        result[name + "_dice"] = metrics(ref, rec)["ink_dice"]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "input",
        type=Path,
        help="One .will or .uim file, or the bundled samples directory",
    )
    parser.add_argument("output", type=Path)
    parser.add_argument("--compare", action="store_true")
    args = parser.parse_args()
    files = (
        sources(args.input) if args.input.is_dir() else [(args.input, args.input.stem)]
    )
    results = [convert(f, args.output / name, args.compare) for f, name in files]
    with (args.output / "metrics.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=results[0])
        writer.writeheader()
        writer.writerows(results)
