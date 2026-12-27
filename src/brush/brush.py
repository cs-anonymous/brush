"""B1 round-pen strokes. Decode/render a .brush file without the Wacom SDK."""

from pathlib import Path
import argparse

import cv2
import numpy as np
from scipy.interpolate import CubicSpline

SIDE = 960
# Grid units per pixel, tolerance in canvas pixels.
LEVELS = {
    "sketch": (1, 3.5),
    "mini": (1, 1.25),
    "economy": (2, 0.76),
    "balanced": (3, 0.42),
    "fine": (10, 0.13),
    "detail": (20, 0.055),
    "micro": (40, 0.025),
}


def distance(points):
    delta = np.diff(points, axis=0) * [1, 1, 0.5]
    return np.r_[0.0, np.linalg.norm(delta, axis=1).cumsum()]


def spline(points):
    d = distance(points)
    keep = np.r_[True, np.diff(d) > 1e-8]
    if keep.sum() < 2:
        return None
    return CubicSpline(d[keep], points[keep], bc_type="natural")


def simplify(path, tolerance):
    """Refine where the center or radius departs from a provisional spline."""
    d = distance(path)
    if d[-1] < tolerance * 0.1:
        return path[:1]
    knots = np.array([0, len(d) - 1])
    for _ in range(32):
        reduced = path[knots]
        fn = spline(reduced)
        if fn is None:
            if len(knots) > 2:
                return reduced
            knots = np.unique([0, len(d) // 2, len(d) - 1])
            continue
        t = np.interp(d, d[knots], distance(reduced))
        delta = path - fn(t)
        error = np.hypot(delta[:, 0], delta[:, 1]) + 0.5 * abs(delta[:, 2])
        add = []
        for i, j in zip(knots, knots[1:]):
            k = i + error[i:j].argmax()
            if k != i and error[k] > tolerance:
                add.append(k)
        if not add:
            break
        knots = np.sort(np.r_[knots, add])
    return path[knots]


def encode(paths, level):
    grid, tol = LEVELS[level]
    # Width has its own decimal scale. The largest width determines its field length.
    width_scale = max(grid, 4)
    digits = len(str(SIDE * grid))
    lines = [f"B1 {grid} {width_scale}"]
    previous = None
    for color, path in paths:
        if color != previous:
            lines.append("#" + color)
            previous = color
        reduced = simplify(path, tol)
        points = np.rint(reduced * [grid, grid, width_scale]).astype(int)
        points[:, 2] = points[:, 2].clip(min=1)
        assert points[:, :2].min() >= 0 and points[:, :2].max() < 10**digits
        if np.ptp(reduced[:, 2]) <= tol:
            prefix = "W" + str(round(np.median(points[:, 2])))
            width_digits = 0
        else:
            width_digits = len(str(points[:, 2].max()))
            prefix = "V" + str(width_digits)
        fields = []
        for x, y, w in points:
            word = f"{x:0{digits}d}{y:0{digits}d}"
            if width_digits:
                word += f"{w:0{width_digits}d}"
            fields.append(word)
        lines.append(prefix + " " + "".join(fields))
    return "\n".join(lines) + "\n"


def readable(text):
    """Expose x,y,width as individual editable fields, preserving the integer grid."""
    tag, g, q = text.splitlines()[0].split()
    lines = [f"{tag} {g} {q}"]
    previous = None
    for (color, points), line in zip(
        unpack(text),
        (x for x in text.splitlines() if x.startswith(("V", "W"))),
        strict=True,
    ):
        if previous != color:
            lines.append("#" + color)
            previous = color
        points = np.rint(points * [int(g), int(g), int(q)]).astype(int)
        if line.startswith("W"):
            lines.append(
                line.split()[0] + " " + " ".join(f"{x},{y}" for x, y, w in points)
            )
        else:
            lines.append("V " + " ".join(f"{x},{y},{w}" for x, y, w in points))
    return "\n".join(lines) + "\n"


def unpack(text):
    header, *lines = text.splitlines()
    tag, g, q = header.split()
    if tag != "B1":
        raise ValueError("Expected B1")
    grid, scale = int(g), int(q)
    digits = len(str(SIDE * grid))
    color = None
    for line in lines:
        if line.startswith("#"):
            color = line[1:]
            if len(bytes.fromhex(color)) != 4:
                raise ValueError("Expected RGBA")
        elif line.startswith("D "):
            continue  # Optional sensor data is independent of the rendered width.
        else:
            mode, data = line.split(maxsplit=1)
            if "," in data:
                points = np.array([list(map(int, w.split(","))) for w in data.split()])
                if mode.startswith("W"):
                    points = np.column_stack(
                        (points, np.full(len(points), int(mode[1:])))
                    )
                yield color, points / [grid, grid, scale]
                continue
            n = int(mode[1:])
            step = 2 * digits + (n if mode[0] == "V" else 0)
            if not color or mode[0] not in "WV" or len(data) % step:
                raise ValueError("Bad stroke record")
            xyw = []
            for i in range(0, len(data), step):
                x, y = int(data[i : i + digits]), int(data[i + digits : i + 2 * digits])
                w = int(data[i + 2 * digits : i + step]) if mode[0] == "V" else n
                xyw.append((x / grid, y / grid, w / scale))
            yield color, np.array(xyw)


def decode(text):
    for color, points in unpack(text):
        curve = spline(points)
        if curve is None:
            yield color, points[:1]
        else:
            steps = np.maximum(2, np.ceil(np.diff(curve.x) / 1.5).astype(int))
            t = np.interp(np.arange(steps.sum() + 1), np.r_[0, steps.cumsum()], curve.x)
            p = curve(t)
            p[:, 2] = np.maximum(p[:, 2], 0.01)
            yield color, p


def render(paths, side=SIDE):
    """Sweep a variable-radius circular nib. Composite once per stroke."""
    ss = 5
    image = np.full((side, side, 3), 255, np.uint8)
    theta = np.arange(24) * np.pi / 12
    circle = np.stack([np.cos(theta), np.sin(theta)], axis=1)
    for color, path in paths:
        path = path * (side / SIDE)
        xy = path[:, :2]
        r = path[:, 2:3] * 0.5
        x0, y0 = np.floor((xy - r).min(axis=0) - 1).astype(int).clip(0, side)
        x1, y1 = np.ceil((xy + r).max(axis=0) + 1).astype(int).clip(0, side)
        if x0 == x1 or y0 == y1:
            continue
        mask = np.zeros(((y1 - y0) * ss, (x1 - x0) * ss), np.uint8)
        centers = (xy - [x0, y0]) * ss - 0.5
        rings = (
            centers[:, None, :] + np.maximum(0.05, r * ss - 0.5)[:, :, None] * circle
        )
        rings = np.rint(rings * 16).astype(np.int32)
        if len(rings) == 1:
            cv2.fillConvexPoly(mask, rings[0], 255, shift=4)
        for i in range(len(rings) - 1):
            hull = cv2.convexHull(rings[i : i + 2].reshape(-1, 2))
            cv2.fillConvexPoly(mask, hull, 255, shift=4)
        rgba = np.array(list(bytes.fromhex(color)), np.float32)
        a = cv2.resize(mask, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA)
        a = a[:, :, None] * (rgba[3] / 65025)
        crop = image[y0:y1, x0:x1]
        crop[:] = np.rint(crop * (1 - a) + rgba[:3] * a).clip(0, 255)
    return image


def save(path, rgb):
    if not cv2.imwrite(str(path), rgb[:, :, ::-1]):
        raise OSError(path)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--side", type=int, default=SIDE)
    args = cli.parse_args()
    if args.input.suffix == ".brz":
        from archive import unpack_archive

        text = unpack_archive(args.input.read_bytes())
    else:
        text = args.input.read_text()
    save(args.output, render(decode(text), args.side))
