"""Run the topology pass separately from the soft-light fit."""

from concurrent.futures import ProcessPoolExecutor
import json
import argparse
import shutil
import time
import cv2
from zipfile import ZipFile, ZIP_DEFLATED
import csv

from fair_layers import dest as base, old, make, rows, here
from fair_edges import paths, smooth
from junctions import reconnect

dest = base.parent / "brush-refined"


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def generate(row):
    key = str(row["id"])
    d = dest / key
    d.mkdir(exist_ok=True, parents=True)
    t = time.time()
    for f in ("reference.png", "thumb.jpg", "fair.js"):
        shutil.copyfile(base / key / f, d / f)
    line = cv2.imread(str(old / key / "line.png"), 0)
    cv2.imwrite(str(d / "line.png"), line)
    ink = (
        1
        - cv2.resize(line, (960, 960), interpolation=cv2.INTER_AREA).astype(float) / 255
    )
    prev = (base / key / "fair.brush").read_text()
    code, events = reconnect(prev, ink)
    (d / "events.json").write_text(dump(events))
    obj = make(row, folder=dest, code=code)
    lines = list(paths(obj))
    smooth(obj, lines)
    (d / "joined.json").write_text(dump(obj))
    (d / "joined.js").write_text(f"loadProject({key},{dump(obj)})")
    print(
        key,
        len(events),
        [sum(e["kind"] == k for e in events) for k in ["join", "T", "X"]],
        round(time.time() - t, 1),
        flush=True,
    )


def page():
    data = json.loads((base / "manifest.json").read_text())
    for row in data:
        d = dest / str(row["id"])
        row["events"] = json.loads((d / "events.json").read_text())
        row["refined"] = True
    (dest / "manifest.json").write_text(dump(data))
    engine = (here / "renderer.js").read_text().split("// Only the viewport")[0]
    html = (here / "light.html").read_text().replace("/*ENGINE*/", engine)
    html = html.replace("/*SOFT*/", (here / "soft.js").read_text())
    (dest / "index.html").write_text(
        html.replace("PANEL_ROWS", dump(data).replace("<", r"\u003c"))
    )


def package():
    data = json.loads((dest / "manifest.json").read_text())
    assert len(data) == 32
    with (dest / "junctions.csv").open("w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            [
                "id",
                "type",
                "x",
                "y",
                "oldStrokeIds",
                "newStrokeIds",
                "before",
                "proposed",
                "after",
            ]
        )
        for row in data:
            for e in row["events"]:
                w.writerow(
                    [
                        row["id"],
                        e["kind"],
                        *e["xy"],
                        e["old"],
                        e["new"],
                        e["before"],
                        e["proposed"],
                        e["after"],
                    ]
                )
    with ZipFile(dest.with_suffix(".zip"), "w", ZIP_DEFLATED) as gallery, ZipFile(
        dest.parent / "brush-refined-projects.zip", "w", ZIP_DEFLATED
    ) as projects:
        for f in ["index.html", "manifest.json", "results.csv", "junctions.csv"]:
            gallery.write(dest / f, f)
        for row in data:
            k = str(row["id"])
            d = dest / k
            for f in ["reference.png", "thumb.jpg", "soft.js", "joined.js", "fair.js"]:
                gallery.write(d / f, k + "/" + f)
            p = json.loads((d / (k + ".brush.json")).read_text())
            assert p["stroke"]["b6a"] == (d / "fair.brush").read_text()
            assert all(
                0 <= dot[0] < len(p["fill"])
                for paints in p["radial"].values()
                for dot in paints
            )
            assert len(p["fill"]) <= 200
            projects.write(d / (k + ".brush.json"), k + ".brush.json")
            projects.write(d / "fair.brush", k + ".brush")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--page", action="store_true")
    parser.add_argument("--zip", action="store_true")
    args = parser.parse_args()
    if args.zip:
        page()
        package()
    elif args.page:
        page()
    else:
        with ProcessPoolExecutor(12) as pool:
            list(
                pool.map(
                    generate,
                    [r for r in rows() if not args.ids or str(r["id"]) in args.ids],
                )
            )
