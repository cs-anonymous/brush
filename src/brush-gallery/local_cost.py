"""Estimate text cost of selecting entire V4 strokes touching manual face boxes."""

from clean import sample, region, faces, root, experiment
import statistics


def measure(k):
    code = (root / k / "V4.brush").read_text()
    header, fields, *rows = code.splitlines(keepends=True)
    paths, _ = sample(code)
    selected = [
        row
        for row, path in zip(rows, paths, strict=True)
        if region(k, path[:, 0], path[:, 1], 960).any()
    ]
    return len(experiment.enc.encode(header + fields + "".join(selected)))


if __name__ == "__main__":
    costs = [measure(k) for k in faces]
    print(
        min(costs), statistics.median(costs), max(costs), sum(c <= 4096 for c in costs)
    )
