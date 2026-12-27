"""Additional paired comparison: require BOTH scores of each B1 reference."""

from pathlib import Path
import csv
import cv2
from benchmark import load, metrics, tokens, write_csv
from measure import PREVIOUS, OUT
from fit_pen import encode
import tsv


def match(file, trials):
    key = file.stem
    reference = PREVIOUS[key]
    _, paths, _ = load(file)
    ref = cv2.imread(f"results/{key}/source.png")[:, :, ::-1].copy()

    def passes(row):
        return all(float(row[k]) >= float(reference[k]) for k in ("ssim", "ink_dice"))

    def run(grid, tol, prune):
        score, points = encode(paths, grid, tol, tokens, prune)
        result = dict(
            grid=grid,
            tolerance=tol,
            prune=int(prune),
            points=points,
            tokens=tokens(score),
            **metrics(ref, tsv.image(score)),
        )
        return result, score

    valid = [r for r in trials if r["name"] == key and passes(r)]
    if valid:
        r = min(valid, key=lambda x: int(x["tokens"]))
        result, score = run(int(r["grid"]), float(r["tolerance"]), int(r["prune"]))
        assert all(float(v) == float(r[k]) for k, v in result.items())
    else:
        for grid, tol in [(16, 0.12), (20, 0.1), (30, 0.065), (60, 0.025)]:
            result, score = run(grid, tol, False)
            if passes(result):
                break
    assert passes(result)
    (OUT / key / "matched.tsv").write_text(score)
    return dict(
        name=key,
        b1_ssim=reference["ssim"],
        b1_ink_dice=reference["ink_dice"],
        b1_packed=reference["tokens"],
        b1_edit=reference["edit_tokens"],
        **result,
    )


if __name__ == "__main__":
    trials = list(csv.DictReader((OUT / "pen.csv").open()))
    rows = [match(f, trials) for f in sorted(Path("samples/will").glob("*.will"))]
    write_csv(OUT / "matched.csv", rows)
    print("Matched", len(rows), "drawings,", sum(x["tokens"] for x in rows), "tokens")
