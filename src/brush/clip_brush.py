"""Inspect one CLIP or single-project ZIP. Export ordinary spline layers separately."""

import argparse
import json
import sqlite3
import struct
import zipfile
from pathlib import Path

import cv2
import numpy as np
import tiktoken

import tsv
from brush import SIDE, save


def project(path):
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as z:
            (item,) = [f for f in z.infolist() if f.filename.lower().endswith(".clip")]
            data = z.read(item)
    else:
        data = path.read_bytes()
    if data[:8] != b"CSFCHUNK":
        raise ValueError("Expected CSFCHUNK")
    i = 24
    blocks = {}
    sql = None
    while i < len(data):
        tag, n = struct.unpack_from(">8sQ", data, i)
        i += 16
        if i + n > len(data):
            raise ValueError("Truncated CLIP chunk")
        buf = memoryview(data)[i : i + n]
        if tag == b"CHNKSQLi":
            sql = buf
        if tag == b"CHNKExta":
            k = struct.unpack_from(">Q", buf)[0]
            size = struct.unpack_from(">Q", buf, 8 + k)[0]
            if size + 16 + k != n:
                raise ValueError("Invalid external block")
            blocks[bytes(buf[8 : 8 + k])] = buf[16 + k :]
        i += n
    db = sqlite3.connect(":memory:")
    db.deserialize(sql)
    db.execute("pragma trusted_schema=off")
    db.execute("pragma query_only=on")
    return db, blocks


def strokes(buf):
    i = 0
    while i < len(buf):
        h, s, p, d, n, flags = struct.unpack_from(">6I", buf, i)
        if (
            (h, s) not in [(88, 72), (92, 76)]
            or p != 88
            or d != 88
            or flags & 0xFD != 0x81
        ):
            raise ValueError(
                f"Unsupported non-spline or layout at {i}: {h,s,p,d,hex(flags)}"
            )
        if n < 2 or i + h + p * n > len(buf):
            raise ValueError("Invalid stroke length")
        radius = struct.unpack_from(">d", buf, i + h - 12)[0]
        pts = []
        for j in range(i + h, i + h + p * n, p):
            x, y, point_flags, factor = struct.unpack_from(">dd16xI20xf", buf, j)
            pts.append((x, y, 2 * radius * factor, point_flags & 1))
        if not np.isfinite(pts).all():
            raise ValueError("Invalid stroke coordinates")
        yield np.array(pts), bool(flags & 0x100)
        i += h + p * n


def encode(paths, width, height, offset, grid, width_scale):
    zoom = SIDE / max(width, height)
    rows = []
    for pts, closed in paths:
        xy = (pts[:, :2] + offset - [width / 2, height / 2]) * zoom + SIDE / 2
        points = np.rint(xy * grid).astype(int)
        w = np.maximum(1, np.rint(pts[:, 2] * zoom * 8 * width_scale)).astype(int)
        if np.ptp(w) == 0:
            w = w[:1]
        words = [
            tsv.pair(pt) + ("!" if corner else "")
            for pt, corner in zip(points, pts[:, 3])
        ]
        rows.append(
            dict(
                W=" ".join(map(str, w)),
                G="k " + " ".join(words) + (" z" if closed else ""),
            )
        )
    return tsv.score(grid, 8, rows).replace("!!B2 ", "!!B2K ", 1)


def run(path, out, grid, selected, width_scale):
    db, blocks = project(path)
    width, height = db.execute("select CanvasWidth,CanvasHeight from Canvas").fetchone()
    layers = db.execute(
        "select MainId,LayerName,LayerVisibility,LayerOffsetX,LayerOffsetY from Layer"
    ).fetchall()
    grouped = {}
    if db.execute(
        "select 1 from sqlite_master where name='VectorObjectList'"
    ).fetchone():
        for lid, key in db.execute(
            "select LayerId,VectorData from VectorObjectList order by MainId"
        ):
            if key:
                grouped.setdefault(lid, []).append(key)
    report = dict(
        width_scale=width_scale,
        grid=grid,
        canvas=[width, height],
        layer_records=len(layers),
        vector_layers=[],
    )
    out.mkdir(exist_ok=True, parents=True)
    for lid, name, visible, x, y in layers:
        if lid not in grouped or (selected and lid not in selected):
            continue
        paths = [stroke for key in grouped[lid] for stroke in strokes(blocks[key])]
        if not paths:
            continue
        code = encode(paths, width, height, [x, y], grid, width_scale)
        score = out / f"{lid}.brush"
        score.write_text(code)
        image = tsv.image(score.read_text())
        save(out / f"{lid}.png", image)
        info = dict(
            id=lid,
            name=name,
            visible=bool(visible & 1),
            paths=len(paths),
            closed=sum(c for _, c in paths),
            points=sum(len(p) for p, _ in paths),
            tokens=len(tiktoken.get_encoding("o200k_base").encode_ordinary(code)),
        )
        report["vector_layers"].append(info)
    if report["vector_layers"]:
        preview = db.execute("select ImageData from CanvasPreview limit 1").fetchone()
        if preview:
            ref = cv2.imdecode(
                np.frombuffer(preview[0], np.uint8), cv2.IMREAD_GRAYSCALE
            )
            cv2.imwrite(str(out / "preview.png"), ref)
    db.close()
    (out / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--grid", type=int, default=2)
    parser.add_argument("--layer", type=int, action="append")
    parser.add_argument("--width-scale", type=float, default=1.0)
    args = parser.parse_args()
    run(args.input, args.out, args.grid, args.layer, args.width_scale)
