"""Estimate feather masks and editable radial paints using aligned render samples."""

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys
import numpy as np
import cv2

cv2.setNumThreads(1)
root = Path(__file__).resolve().parents[2] / "build/brush-refined"


def over(base, rgba):
    return base * (1 - rgba[:, :, 3:]) + rgba[:, :, :3]


def blur(a, s):
    return cv2.GaussianBlur(a, (0, 0), s, borderType=cv2.BORDER_CONSTANT)


def loss(target, pred, w):
    # Truncate the influence of missing ink on fit decisions.
    x = abs(target - pred)
    return w * np.minimum(100, x).mean(2) * (12 + np.minimum(85, x).mean(2))


def feather(layer, render, target, w, material=False):
    original = loss(target, render(layer), w)
    best = 0
    result = None, layer
    for sigma in [2.8, 7.5, 14.0]:
        trial = blur(layer, sigma)
        gain = original - loss(target, render(trial), w)
        local = blur(gain, 4.0)
        if material:
            # Only relax low-contrast interior seams. Keep silhouette and
            # saturated material boundaries sharp, with a margin for the mask.
            jump = np.max(abs(trial[:, :, :3] - layer[:, :, :3]), axis=2)
            guard = (jump > 16) | (trial[:, :, 3] < 0.992)
            local[cv2.dilate(guard.astype("u1"), np.ones((11, 11), "u1")) > 0] = 0
        use = (local > 9).astype("uint8")
        use = cv2.morphologyEx(use, cv2.MORPH_CLOSE, np.ones((9, 9), "u1"))
        # Export a few vector masks, not an opacity map.
        components = cv2.findContours(use, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[
            0
        ]
        candidates = []
        for poly in components:
            if cv2.contourArea(poly) < 100:
                continue
            simple = cv2.approxPolyDP(poly, 2.6, True)
            if len(simple) < 3:
                continue
            x, y, u, v = cv2.boundingRect(simple)
            mask = np.zeros((v, u), "u1")
            cv2.fillPoly(mask, [simple - [x, y]], 1)
            if material and np.any(guard[y : y + v, x : x + u] & mask.astype(bool)):
                continue
            score = (gain[y : y + v, x : x + u] * mask).sum() - 1800 * len(simple)
            if score > 18000:
                candidates.append((score, simple))
        if not candidates:
            continue
        rings = [p for _, p in sorted(candidates, key=lambda t: -t[0])[:55]]
        matte = np.zeros_like(w)
        cv2.fillPoly(matte, rings, 1.0)
        t = blur(matte, 3.5)[:, :, None]
        mixed = layer + t * (trial - layer)
        score = (original - loss(target, render(mixed), w)).sum() - sum(
            len(p) * 1800 for p in rings
        )
        if score > best:
            best = score
            result = dict(sigma=sigma, rings=[p.ravel().tolist() for p in rings]), mixed
    return result


def tone(rgb):
    return "#" + bytes(np.clip(np.rint(rgb), 0, 255).astype("uint8")).hex()


def optimize(xy, base, err, w, transmit):
    # Fit a rotated ellipse, testing both isotropic and anisotropic falloff.
    x, y = xy.T
    cov = (
        xy.T * (w * np.exp(-(x * x + y * y) / 1300) * np.linalg.norm(err, axis=1))
    ) @ xy
    angle = round(0.5 * float(np.arctan2(2 * cov[0, 1], cov[0, 0] - cov[1, 1])), 3)
    u = x * np.cos(angle) + y * np.sin(angle)
    v = y * np.cos(angle) - x * np.sin(angle)
    shapes = [(r, r, 0.0) for r in [9, 17, 31, 55, 90, 145]]
    shapes += [
        (r, r * ratio, angle) for r in [18, 34, 61, 101, 144] for ratio in [0.28, 0.55]
    ]
    axis = np.array(shapes, dtype="f")
    t = np.sqrt((u[:, None] / axis[:, 0]) ** 2 + (v[:, None] / axis[:, 1]) ** 2)
    h = np.maximum(0, 1 - t) ** 2 * (1 + 2 * np.minimum(t, 1))
    attenuation = h * transmit[:, None]
    # Use centred colours and double precision for the quadratic expansion.
    # In a constant region the correct gain is zero, even with many samples.
    if not np.any(err):
        return 0, None
    offset = base.mean(0, dtype=float)
    base = base - offset
    m = w[:, None].astype(float) * attenuation
    den = (m * attenuation).sum(0)
    energy = (m * attenuation).T @ base
    dot = m.T @ err
    # Include colour clipping and variation of the material under the paint.
    b2 = (m * attenuation).T @ np.sum(base * base, axis=1)
    bdot = m.T @ np.sum(base * err, axis=1)
    best = 0
    win = None
    for a in [32, 65, 110, 160, 218]:
        opacity = a / 255
        rgb = (
            np.clip(
                np.rint(
                    offset + (energy + dot / opacity) / np.maximum(0.001, den[:, None])
                ),
                0,
                255,
            )
            - offset
        )
        score = 2 * opacity * ((dot * rgb).sum(1) - bdot) - opacity**2 * (
            den * (rgb * rgb).sum(1) - 2 * (energy * rgb).sum(1) + b2
        )
        score[den < 3] = 0
        j = score.argmax()
        if score[j] > best:
            best = score[j]
            win = shapes[j], a, rgb[j] + offset, h[:, j]
    return best, win


def radials(flat, shadow, light, target, weight, owner):
    step = 3
    sl = np.s_[1::step, 1::step]
    lower = over(flat, shadow)[sl].copy()
    top = light[sl]
    result = {"shadow": [], "highlight": []}
    w = weight[sl]
    ids = owner[sl]
    outside = (ids < 0) | (w < 0.21)
    y, x = np.indices(w.shape)
    x, y = x * step + 1.5, y * step + 1.5
    error = target[sl] - over(lower, top)
    # Greedy pursuit in screen space; refine centre, axes, alpha and colour
    # inside the chosen material. Revisit hotspots after each batch.
    for _ in range(4):
        score = np.zeros_like(w)
        for r in [2.6, 6.2, 12.0]:
            avg = blur(error * w[:, :, None], r)
            score = np.maximum(score, np.linalg.norm(avg, axis=2) * r**0.66)
        score[outside] = 0
        candidates = np.argwhere(
            (score == cv2.dilate(score, np.ones((7, 7), "u1"))) & (score > 12)
        )
        retained = 0
        for iy, ix in sorted(candidates, key=lambda a: -score[tuple(a)])[:46]:
            region = np.s_[max(0, iy - 49) : iy + 50, max(0, ix - 49) : ix + 50]
            valid = (ids[region] == ids[iy, ix]) & (w[region] > 0)
            yy, xx = np.nonzero(valid)
            if len(xx) < 16:
                continue
            yy += region[0].start
            xx += region[1].start
            loc = (yy, xx)
            cx, cy = x[iy, ix], y[iy, ix]
            xy = np.column_stack((x[loc] - cx, y[loc] - cy)).astype("f")
            residual = error[loc]
            weight_local = w[loc] / np.maximum(1, np.linalg.norm(residual, axis=1) / 75)
            direction = np.exp(-np.sum(xy**2, axis=1) / 240) * weight_local
            dark = (direction @ residual) @ [0.299, 0.587, 0.114] < 0
            visible = 1 - top[loc][:, 3] if dark else np.ones(len(xx), "f")
            surface = lower[loc] if dark else target[sl][loc] - residual
            gain, win = optimize(xy, surface, residual, weight_local, visible)
            if gain * step**2 < 95000 or win is None:
                continue
            (rx, ry, angle), opacity, rgb, h = win
            change = (rgb - surface) * (h * opacity / 255)[:, None]
            shift = change * visible[:, None]
            if (
                weight_local @ (np.abs(residual) - np.abs(residual - shift)).sum(1)
            ) < 24:
                continue
            error[loc] -= shift
            if dark:
                lower[loc] += change
            result["shadow" if dark else "highlight"].append(
                [
                    int(ids[iy, ix]),
                    float(cx),
                    float(cy),
                    rx,
                    round(ry, 2),
                    angle,
                    tone(rgb),
                    opacity,
                ]
            )
            retained += 1
            if retained == 15:
                break
        if not retained:
            break
    return result


def run(key):
    d = root / key
    obj = json.loads((d / "joined.json").read_text())

    def rgba(name):
        p = cv2.imread(str(d / (name + ".png")), -1)[:, :, [2, 1, 0, 3]].astype("f")
        p[:, :, 3] /= 255
        p[:, :, :3] *= p[:, :, 3:]
        return p

    target = cv2.imread(str(d / "reference.png"))[:, :, ::-1].astype("f")
    flat = rgba("fill")[:, :, :3]
    owner = cv2.imread(str(d / "owner.png"), -1)
    ids = owner[:, :, 2].astype("i") - 1
    ids[(owner[:, :, 3] < 250) | (ids >= len(obj["fill"]))] = -1
    ink = (
        1
        - cv2.resize(
            cv2.imread(str(d / "line.png"), 0), (960, 960), interpolation=cv2.INTER_AREA
        ).astype("f")
        / 255
    )
    w = np.clip(1 - 1.25 * cv2.dilate(ink, np.ones((3, 3), "u1")), 0, 1)
    w[ids < 0] = 0
    low = rgba("shadow")
    high = rgba("highlight")
    f1, low = feather(low, lambda m: over(over(flat, m), high), target, w)
    f2, high = feather(high, lambda m: over(over(flat, low), m), target, w)
    f0, temp = feather(
        rgba("fill"), lambda m: over(over(m[:, :, :3], low), high), target, w, True
    )
    flat = temp[:, :, :3]
    obj["feather"] = dict(fill=f0, shadow=f1, highlight=f2)
    radial = radials(flat, low, high, target, w, ids)
    obj["radial"] = radial
    raw = json.dumps(obj, separators=(",", ":"), allow_nan=False)
    (d / "soft.js").write_text(f"loadProject({key},{raw})")
    (d / f"{key}.brush.json").write_text(raw)
    print(
        key,
        [f and f["sigma"] for f in (f1, f2)],
        list(map(len, radial.values())),
        len(raw),
        flush=True,
    )


if __name__ == "__main__":
    keys = sys.argv[1:] or [
        str(r["id"]) for r in json.loads((root / "manifest.json").read_text())
    ]
    with ProcessPoolExecutor(10) as pool:
        list(pool.map(run, keys))
