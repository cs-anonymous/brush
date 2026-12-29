"""Use a shared line-constrained mesh and a limited material palette for Brush."""

import ctypes as ct
from concurrent.futures import ProcessPoolExecutor
import argparse
import subprocess
import json
import time

import numpy as np
import cv2
from scipy.cluster.hierarchy import fcluster, linkage, cut_tree
from PIL import Image

from shared import (
    N,
    here,
    out,
    source,
    mesh,
    line,
    alpha,
    b6,
    grid,
    partition,
    paint_fit,
)
from light_layers import pixels, fit_overlay, geometry, rows, prediction
from fair_ink import refit
from layered import multistop

dest = out.parent / "brush-fair"
old = out.parent / "brush-light"


def guided(m, labels, guide=None, force=1.0):
    nodes, tri, nbr, ink = m[:4]
    vertices = nodes[tri]
    edge = np.linalg.norm(
        np.roll(vertices, 1, axis=1) - np.roll(vertices, -1, axis=1), axis=2
    )
    a, b, c = vertices.transpose(1, 0, 2)
    area = 0.5 * np.abs(
        (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1])
        - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    )
    _, ids = np.unique(labels, return_inverse=True)
    ids = np.ascontiguousarray(ids.ravel(), dtype="i")
    size = np.bincount(ids, weights=area)
    # A full pixel of movement costs less close to an ink span. Protect
    # small, high-contrast details (eyelids, jewellery) against collapse.
    xy = np.minimum(vertices.mean(1).astype(int), N - 1)
    confidence = m[4][xy[:, 1], xy[:, 0]]
    protect = 1 + np.minimum(3.0, 24 / np.maximum(size[ids], 1))
    fidelity = area * protect * (0.28 + 0.36 * confidence) / force
    if guide is not None:
        edge[(nbr >= 0) & (guide[:, None] != guide[nbr])] *= 0.045
    edge[ink > 0] *= 0.025
    lib = ct.CDLL(str(dest / "snap.so"))
    snap = lib.snap
    snap.argtypes = [
        ct.c_int,
        ct.c_int,
        *[
            np.ctypeslib.ndpointer(dtype=d, flags="C_CONTIGUOUS")
            for d in ["i", "d", "d", "i"]
        ],
    ]
    snap.restype = None
    snap(len(tri), len(size), nbr, edge, fidelity, ids)
    return ids


def palette(groups, flat, box):
    # Complete linkage prevents chains of slightly different colours
    # gradually bridging all the way between two different materials.
    if len(groups) < 2:
        return np.zeros(len(groups), int)
    x, y, r, b = box
    rgb = flat[y:b, x:r].reshape(-1, 3)
    means = np.array([rgb[ix].mean(0) for ix in groups], dtype="f")
    lab = cv2.cvtColor(means[None] / 255, cv2.COLOR_RGB2Lab)[0]
    tree = linkage(lab, method="complete")
    # Use a tighter palette for crowded scenes, with a hard editing budget.
    cls = fcluster(tree, 4.2, criterion="distance") - 1
    if len(np.unique(cls)) > 155:
        cls = cut_tree(tree, n_clusters=155).ravel()
    return cls


def flat_pass(m, flat, box):
    labels, groups, _ = partition(m, flat, box, 82000, refine=guided)
    cls = palette(groups, flat, box)
    merged = [
        np.concatenate([groups[j] for j in np.flatnonzero(cls == i)])
        for i in range(cls.max() + 1)
    ]
    order = np.argsort([-len(g) for g in merged])
    ids = np.argsort(order)[cls[labels]]
    paints = []
    base = flat.astype(float)
    for key, xy, w in pixels([merged[i] for i in order], box, m[4]):
        solid, axis = paint_fit(xy, base[key], w)
        paint = [solid, []]
        if axis:
            paint.append(axis)
        paints.append(paint)
        base[key] = prediction(paint, xy)
    return (ids, paints), base


def enrich(p, xy, base, delta, w):
    # Keep opacity fixed. Invert the source-over equation, then optimize
    # the linear colour ramp in paint space. Limit work on very large faces.
    if len(xy) < 140:
        return
    a = int(p[0][-2:], 16) / 255
    if a < 0.075:
        return
    take = slice(None, None, 1 + len(xy) // 4000)
    target = base[take] + delta[take] / a
    q = [p[0][:7], []]
    if len(p) > 2:
        q.append([*p[2][:4], p[2][4][:7], p[2][5][:7]])
    weight = w[take] + 0.55
    colors = prediction(q, xy[take])
    err = target - colors
    weight /= np.sqrt(1 + np.mean((err * a) ** 2, axis=1) / 640)
    multistop(q, xy[take], target, weight)
    if len(q) < 3 or len(q[2]) <= 6:
        return
    e = target - prediction(q, xy[take])
    gain = weight @ np.sum(err * err - e * e, axis=1) * a * a
    if gain > max(5200, weight.sum() * 7):
        p[2:] = [[*q[2][:4], *[s + p[0][-2:] for s in q[2][4:]]]]


def lighting(m, box, base, delta, sign, guide):
    signal = np.ascontiguousarray(
        np.clip(42 + sign * delta, 0, 255).round(), dtype="u1"
    )
    # The existing material outlines act like ink in the region solver,
    # but only real strokes get a source-curve reference when exporting.
    barriers = m[3].copy()
    nbr = m[2]
    barriers[(nbr >= 0) & (guide[:, None] != guide[nbr])] = 1
    guided_mesh = (*m[:3], barriers, *m[4:])
    labels, groups, _ = partition(
        guided_mesh,
        signal,
        box,
        109000,
        refine=lambda _, ids: guided(m, ids, guide, force=0.86),
    )
    keep = np.full(len(groups), -1, int)
    paints = []
    for i, (key, xy, w) in enumerate(pixels(groups, box, m[4])):
        p = fit_overlay(xy, base[key], delta[key], w)
        if p:
            enrich(p, xy, base[key], delta[key], w)
            keep[i] = len(paints)
            paints.append(p)
    return keep[labels], paints


def make(row, folder=dest, code=None):
    start = time.time()
    key = str(row["id"])
    d = folder / key
    d.mkdir(exist_ok=True)
    src = source(out / key, row)
    if code is None:
        code = refit((old / key / "V4.brush").read_text())
    (d / "fair.brush").write_text(code)
    _, colors, target = line(src, old / key, code)
    paths = [p[:, :2] for _, p in b6.decode(alpha.convert(code, True))]
    w, h = row["dimensions"]
    w, h = round(N * w / max(w, h)), round(N * h / max(w, h))
    x, y = (N - w) // 2, (N - h) // 2
    box = (x, y, x + w, y + h)
    img = Image.open(out.parent / "extract" / key / "corrected.png").convert("RGB")
    flat = np.asarray(img.resize((N, N), Image.Resampling.LANCZOS))
    m = mesh(paths, target, box)
    fill, base = flat_pass(m, flat, box)
    delta = target.astype(float) - base
    luma = delta @ [0.299, 0.587, 0.114]
    dark = np.clip(0.5 - luma / 8, 0, 1)[:, :, None]
    passes = dict(
        fill=fill,
        shadow=lighting(m, box, base, delta * dark, -1, fill[0]),
        highlight=lighting(m, box, base, delta * (1 - dark), 1, fill[0]),
    )
    obj = dict(
        version=1,
        size=N,
        grid=grid,
        box=box,
        stroke=dict(b6a=code, colors=colors),
        **geometry(m, passes)
    )
    if folder != dest:
        return obj
    (d / "mesh.json").write_text(
        json.dumps(obj, separators=(",", ":"), allow_nan=False)
    )
    print(
        key,
        round(time.time() - start, 1),
        len(obj["edges"]),
        *[len(obj[k]) for k in passes],
        flush=True
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--jobs", type=int, default=10)
    args = parser.parse_args()
    dest.mkdir(exist_ok=True, parents=True)
    subprocess.run(
        [
            "g++",
            "-std=c++17",
            "-O3",
            "-fPIC",
            "-shared",
            here / "snap.cpp",
            "-o",
            dest / "snap.so",
        ],
        check=True,
    )
    with ProcessPoolExecutor(args.jobs) as pool:
        list(
            pool.map(
                make, [r for r in rows() if not args.ids or str(r["id"]) in args.ids]
            )
        )
