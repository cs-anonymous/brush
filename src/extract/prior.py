"""Inspect published vectorizers on the same JKL crop without re-fitting their geometry."""

from pathlib import Path
import json
import re
import csv
import base64
import cv2
import numpy as np
from playwright.sync_api import sync_playwright

here = Path(__file__).resolve().parents[2]
root = here / "build/prior"


def prepare():
    data = {}
    for k in ["8755417", "8659492", "9246148"]:
        inp = root / "inputs" / f"{k}.png"
        baseline = root.parent / "scales" / k / "crop/1024"
        assert inp.read_bytes() == (baseline / "line.png").read_bytes()
        files = {
            "JKL": "inputs/" + k + ".png",
            "VMV + B6A": "../scales/" + k + "/crop/1024/final.brush",
        }
        d = "result" if k == "8659492" else "res" + k
        for size, folder in [(1024, d), (512, "half")]:
            for stage, label in [("final", "Bézier"), ("refine", "拟合前")]:
                files[f"DeepSketch {size} · {label}"] = (
                    f"{folder}/svg_full/{k}_{stage}.svg"
                )
        files["DeepSketch 512 · RDP"] = f"rdp/svg_full/{k}_final.svg"
        for suffix, n in [("small", 512), ("raw", 1024)]:
            p = root / "inputs" / f"{k}.png.{suffix}.svg"
            if not p.exists():
                continue
            text = re.sub("<image[^>]+>", "", p.read_text()).replace(
                "rgb(232,26,75)", "black"
            )
            text = text.replace("<svg width=", f'<svg viewBox="0 0 {n} {n}" width=')
            out = f"{k}-poly{n}.svg"
            (root / out).write_text(text)
            files[f"PolyVector {n}"] = out
        for n in (8, 16, 32):
            src = root / "result" / f"{k}-{n}.svg"
            if not src.exists():
                continue
            out = f"{k}-marvel{n}.svg"
            (root / out).write_text(src.read_text().replace("clippath", "clipPath"))
            files[f"MARVEL {n}×{n}"] = out
        data[k] = dict(code=(baseline / "final.brush").read_text(), files=files)
    engine = (
        (here / "src/brush-gallery/renderer.js")
        .read_text()
        .split("// Only the viewport")[0]
    )
    html = (
        Path(__file__)
        .with_suffix(".html")
        .read_text()
        .replace("/*ENGINE*/", engine)
        .replace("ROWS_JSON", json.dumps(data))
    )
    (root / "index.html").write_text(html)
    return data


def main():
    data = prepare()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path="/usr/bin/google-chrome",
            args=["--allow-file-access-from-files"],
        )
        p = browser.new_page(viewport={"width": 1580, "height": 980})
        errors = []
        p.on("pageerror", lambda e: errors.append(e))
        p.goto((root / "index.html").as_uri())
        p.wait_for_function("ready()")
        for btn in ["compare", "geometry", "patch", "route"]:
            p.click("#" + btn)
            p.wait_for_function("ready()")
            p.screenshot(path=root / (btn + ".jpg"), quality=96)
        rows = []
        for k, v in data.items():
            p.evaluate("k=>{art.value=k;select();view(512,512,1024)}", k)
            for name, f in v["files"].items():
                if name == "JKL":
                    continue
                p.evaluate("name=>{panels[1].sel.value=name;request()}", name)
                p.wait_for_function("ready()")
                stats, canvas = p.evaluate("measure()")
                target = cv2.imread(str(root / v["files"]["JKL"]), 0)
                pred = cv2.imdecode(
                    np.frombuffer(base64.b64decode(canvas), np.uint8), 0
                )

                def within(a, b):
                    distance = cv2.distanceTransform(
                        (b >= 223).astype(np.uint8), cv2.DIST_L2, 5
                    )
                    return np.mean(distance[a < 223] <= 2)

                stats.extend([within(target, pred), within(pred, target)])
                raw = (root / f).read_text()
                count = (
                    raw.count("<path ") + raw.count("<polyline ")
                    if f.endswith(".svg")
                    else len(raw.splitlines()) - 2
                )
                rows.append([k, name, count, len(raw.encode()), *stats])
        browser.close()
        assert not errors, errors
        with (here / "metrics/prior.csv").open("w") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(
                [
                    "id",
                    "method",
                    "elements",
                    "bytes",
                    "overlap",
                    "coverage",
                    "precision",
                    "target_near_2px",
                    "output_near_2px",
                ]
            )
            w.writerows(rows)


if __name__ == "__main__":
    main()
