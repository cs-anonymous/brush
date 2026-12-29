"""Render and audit the joint fits in the same viewer as the Brush baseline."""

import base64
import csv
import json
from zipfile import ZipFile, ZIP_DEFLATED

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

from brush_gauss import here, keys
from brush_gauss_report import prepare, prefix_for, strip_modes, gray
from brush_order_report import panel
from strips import folder

modes = ("deferred", *strip_modes)


def grid(page, k):
    side = 400
    sheet = Image.new("RGB", (4 * (side + 8) + 8, 2 * side + 72), "#e5edeb")
    font = ImageFont.truetype("msyh.ttc", 20)
    draw = ImageDraw.Draw(sheet)
    if k == keys[0]:
        page.evaluate("view(465,462,3.4)")
    else:
        page.click("#eye")
    for i, (mode, label) in enumerate(
        [
            ("deferred", "上轮"),
            ("local", "局部分类"),
            ("tails", "保留延伸段"),
            ("sparse", "稀疏"),
        ]
    ):
        x = 8 + i * (side + 8)
        page.select_option("#variant", mode)
        count = page.evaluate("strokes.length")
        draw.text((x + 6, 12), f"{label}  /  {count} 笔", font=font, fill="#174a43")
        for row in range(2):
            if page.evaluate("axes") != (row == 0):
                page.click("#axes")
            sheet.paste(
                panel(page, "c").resize((side, side), Image.Resampling.LANCZOS),
                (x, 56 + row * (side + 8)),
            )
    sheet.save(folder / f"{k}-compare.png")


def view(rows):
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        p = b.new_page(viewport={"width": 1500, "height": 870})
        errors = []
        p.on("pageerror", errors.append)
        p.goto((folder / "index.html").as_uri())
        p.wait_for_function("row.unjoinedImage.complete && row.deferredImage.complete")
        assert p.input_value("#variant") == "tails"
        assert p.input_value("#compare") == "deferred"
        p.screenshot(path=folder / "preview.png")
        p.click("#strip")
        assert p.input_value("#compare") == "unjoined"
        assert p.evaluate("model.strips[selection].length>0")
        p.click("#strip")
        assert p.evaluate("model.origins[selection].join(',')==='301,2'")
        p.screenshot(path=folder / "pair.png")
        p.evaluate("window.ink=surface.toDataURL()")
        p.click("#hide")
        assert p.evaluate("ink!==surface.toDataURL()")
        p.click("#clear")
        assert p.evaluate("ink===surface.toDataURL()")
        for tag in strip_modes:
            p.select_option("#variant", tag)
            p.click("#brow")
            assert p.evaluate("strokes[selection].gaps.length===2")
        p.select_option("#compare", "deferred")
        for k in keys:
            p.select_option("#art", k)
            grid(p, k)
            for row in rows:
                if row["image"] != k:
                    continue
                mode = row["mode"]
                p.select_option("#variant", mode)
                data = p.evaluate("surface.toDataURL().split(',')[1]")
                web = cv2.imdecode(np.frombuffer(base64.b64decode(data), np.uint8), 0)
                cpu = gray(prefix_for(k, mode).with_suffix(".png"))
                row["web_mae_255"] = round(cv2.absdiff(cpu, web).mean(), 6)
                assert row["web_mae_255"] < 0.05
        p.set_viewport_size({"width": 390, "height": 830})
        assert p.evaluate("document.documentElement.scrollWidth<=390")
        assert not errors, errors
        b.close()


def report(rows):
    rows = [r for r in rows if r["mode"] in modes]
    view(rows)
    with ZipFile(folder / "paths.zip", "w", ZIP_DEFLATED) as z:
        for row in rows:
            k, mode = row["image"], row["mode"]
            p = prefix_for(k, mode)
            meta = json.loads(p.with_suffix(".json").read_text())
            pairs = (
                []
                if mode == "deferred"
                else json.loads((folder / f"{k}-{mode}-pairs.json").read_text())
            )
            row["candidates"] = len(pairs)
            row["positive"] = sum(r["score"] >= 0.5 for r in pairs)
            row["selected"] = sum(r["status"] == "combined" for r in pairs)
            row["joint_pairs"] = sum(map(len, meta.get("strips", [])))
            row["joint_paths"] = sum(bool(s) for s in meta.get("strips", []))
            row["end_links"] = row["merges"] - row["joint_pairs"]
            for ext in (".brush", ".paint", ".json"):
                z.write(p.with_suffix(ext), p.name + ext)
    with (here / "metrics/brush-strips.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for mode in modes:
        selected = [r for r in rows if r["mode"] == mode]
        print(
            mode,
            {
                key: sum(r[key] for r in selected)
                for key in (
                    "strokes",
                    "points",
                    "joint_pairs",
                    "joint_paths",
                    "end_links",
                    "candidates",
                    "selected",
                    "positive",
                    "short",
                    "sharp_runs",
                    "cuts",
                )
            },
        )


if __name__ == "__main__":
    report(prepare(strips=True))
