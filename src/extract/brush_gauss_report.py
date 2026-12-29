"""Reopen B6A + paint pairs; verify independent browser renders and selection."""

import base64
import csv
import json
import io
from pathlib import Path
import zlib
from zipfile import ZipFile, ZIP_DEFLATED
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright
from brush_gauss import here, root, keys, prior, out, decode, encode, b6, alpha, overlap
from brush_budget import configs, sharp, centers
from brush_structure import folder, pack, unpack, structure_stats

from splat_study import eyes, measure_parts

structural = ["structure", "detail"]

variants = [
    "initial",
    "direct",
    "joined",
    "full",
    "balanced",
    "light",
    "stress",
    "vmv",
    *configs,
    *structural,
]


def url(file):
    return base64.b64encode(file.read_bytes()).decode()


def percent(x):
    return f"{100 * x:.2f}%"


def gray(file):
    return cv2.cvtColor(cv2.imread(str(file)), cv2.COLOR_BGR2GRAY)


# Each output has a specific set of input row numbers for selection.
ordered = {
    "early": ("unjoined", "unjoined"),
    "protected": ("protected", "unjoined"),
    "deferred": ("deferred", "unjoined"),
    "both": ("both", "full"),
    "matching": ("matching", "unjoined"),
    "cleanDirect": ("direct", "direct"),
    "cleanJoined": ("joined", "joined"),
}


strip_modes = ("tails", "sparse", "strips", "local")


def prefix_for(k, tag):
    if tag == "restore":
        return out / "restore" / f"{k}-{tag}"
    if tag in strip_modes:
        return out / "strips" / f"{k}-{tag}"
    if tag in ordered:
        return out / "ordering" / f"{k}-{ordered[tag][0]}"
    return (folder if tag in structural else out) / f"{k}-{tag}"


def prepare(order=False, strips=False, restore=False):
    strips = strips or restore
    order = order or strips
    rows = []
    data = {}
    for k in keys:
        jkl = prior / f"inputs/{k}.png"
        assert (
            jkl.read_bytes()
            == (here / "build/scales" / k / "crop/1024/line.png").read_bytes()
        )
        ref = gray(jkl)
        gs = root / f"splat/{k}-gs-web.png"
        raw = gray(gs)
        chains = (root / f"splat/{k}.bin").stat().st_size // 112
        x, y = eyes[k]
        roi = np.s_[y - 72 : y + 72, x - 110 : x + 110]
        data[k] = dict(
            jkl=url(jkl),
            orig=url(root / k / "original.png"),
            base=url(root / f"splat/{k}-brush-web.png"),
            gs=url(gs),
            chains=chains,
            balancedImage=url(out / f"{k}-balanced.png"),
            fullImage=url(out / f"{k}-full.png"),
            guardImage=url(out / f"{k}-guard.png"),
            overlap=percent(overlap(ref, raw)),
            eye=[x, y],
        )
        if strips:
            data[k]["deferredImage"] = url(
                prefix_for(k, "deferred").with_suffix(".png")
            )
        if order:
            for tag in ("structure", "early", "protected", "unjoined"):
                data[k][tag + "Image"] = url(prefix_for(k, tag).with_suffix(".png"))
        modes = variants + (["unjoined", *ordered] if order else [])
        if strips:
            modes.extend(strip_modes)
        if restore:
            modes.append("restore")
            data[k]["otherEye"] = centers[k][1]
            data[k]["tailsImage"] = url(prefix_for(k, "tails").with_suffix(".png"))
        for tag in modes:
            is_strip = tag in strip_modes or tag == "restore"
            origin = ordered[tag][1] if tag in ordered else "full"
            if is_strip:
                origin = "unjoined"
            prefix = prefix_for(k, tag)
            file = prefix.with_suffix(".brush")
            text = file.read_text()
            style = prefix.with_suffix(".paint").read_bytes()
            if tag in structural or tag in ordered or is_strip:
                paths, gaps = unpack(text, style)
                assert pack(paths, gaps) == (text, style)
            else:
                paths = list(decode(text, style))
                gaps = [[] for _ in paths]
                assert encode(paths) == (text, style)
            # Exercise the project decoder including the natural spline and PCHIP.
            flat = list(b6.decode(alpha.convert(text, True)))
            assert len(flat) == len(paths)
            assert all(np.isfinite(a).all() and np.all(a[:, 2] > 0) for _, a in flat)
            points = sum(len(p[0]) for p in paths)
            widths = sum(len(p[1]) for p in paths)
            assert max(len(p[1]) for p in paths) <= 7
            spans = points - len(paths)
            img = gray(prefix.with_suffix(".png"))
            score = overlap(ref, img)
            size = len(text) + len(style)
            origins = None
            strips_by_line = None
            if tag in configs:
                assert len(paths) == configs[tag][keys.index(k)]
                if tag != "prune":
                    origins = json.loads(prefix.with_suffix(".json").read_text())
                    assert len(origins) == len(paths)
                    assert all(1 <= len(o) <= 2 for o in origins)
                    ids = [i for group in origins for i in group]
                    assert (
                        len(ids) == len(set(ids))
                        and min(ids) > 0
                        and max(ids) <= data[k]["full"]["count"]
                    )
            if tag in structural or tag in ordered or is_strip:
                provenance = json.loads(prefix.with_suffix(".json").read_text())
                origins = provenance["origins"]
                if is_strip:
                    strips_by_line = provenance["strips"]
                    assert len(strips_by_line) == len(paths)
                    for ids, group in zip(origins, strips_by_line, strict=True):
                        assert all(set(strip["ids"]) <= set(ids) for strip in group)
                assert len(origins) == len(paths)
                assert all(
                    1 <= i <= data[k][origin]["count"] for ids in origins for i in ids
                )
            rows.append(
                dict(
                    image=k,
                    mode=tag,
                    strokes=len(paths),
                    points=points,
                    spans=spans,
                    widths=widths,
                    brush_bytes=len(text),
                    paint_bytes=len(style),
                    total_bytes=size,
                    zlib_bytes=len(zlib.compress(text.encode() + style, 9)),
                    overlap=score,
                    eye_overlap=overlap(ref[roi], img[roi]),
                    gs_eye_overlap=overlap(ref[roi], raw[roi]),
                    gs_overlap=overlap(ref, raw),
                    merges=sum(len(o) - 1 for o in origins) if origins else 0,
                    cuts=sum(map(len, gaps)),
                    sharp=sum(sharp(path) for path in paths),
                    sharp_merges=sum(
                        len(o) >= 2 and sharp(path)
                        for o, path in zip(origins, paths, strict=True)
                    )
                    if origins
                    else 0,
                )
            )
            if tag in [*structural, "guard", *ordered, *strip_modes, "restore"]:
                rows[-1].update(structure_stats(paths, gaps, k, ref / 255))
            if restore:
                u, v = centers[k][1]
                other = np.s_[v - 72 : v + 72, u - 110 : u + 110]
                rows[-1]["other_eye_overlap"] = overlap(ref[other], img[other])
            if tag in ("matching", "cleanDirect", "cleanJoined"):
                continue
            data[k][tag] = dict(
                brush=text,
                source=origin,
                count=len(paths),
                origins=origins,
                strips=strips_by_line,
                paint=base64.b64encode(style).decode(),
                points=points,
                turns=rows[-1].get("sharp_runs"),
                eyeScores=[
                    percent(score)
                    for score in (
                        rows[-1]["eye_overlap"],
                        rows[-1]["other_eye_overlap"],
                    )
                ]
                if restore
                else None,
                spans=spans,
                bytes=size,
                overlap=percent(score),
            )
    source = Path(__file__).with_name("brush_gauss.html").read_text()
    engine = (
        (here / "src/brush-gallery/renderer.js").read_text().split("function sweep(")[0]
    )
    destination = out / "ordering" if order else out
    if strips:
        destination = out / "strips"
    if restore:
        destination = out / "restore"
    (destination / "index.html").write_text(
        source.replace("/*ENGINE*/", engine).replace("DATA_JSON", json.dumps(data))
    )
    return rows


def verify(rows):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        p = browser.new_page(viewport={"width": 1440, "height": 850})
        errors = []
        p.on("pageerror", lambda e: (errors.append(e), print(e)))
        p.goto((out / "index.html").as_uri())
        assert not errors
        p.screenshot(path=folder / "axes.png")
        # Same field of view, both centerlines and rendered ink.
        panels = []
        for axes in (True, False):
            for canvas in ("b", "c"):
                data = p.evaluate("el('" + canvas + "').toDataURL().split(',')[1]")
                panels.append(
                    Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")
                )
            if axes:
                p.click("#axes")
        p.click("#axes")
        side = 640
        sheet = Image.new("RGB", (2 * side + 24, 2 * side + 76), "#e7edeb")
        draw = ImageDraw.Draw(sheet)
        font = ImageFont.truetype("DejaVuSans.ttf", 22)
        for i, panel in enumerate(panels):
            x, y = 8 + (i % 2) * (side + 8), 58 + (i // 2) * (side + 8)
            sheet.paste(panel.resize((side, side), Image.Resampling.LANCZOS), (x, y))
            if i < 2:
                name = ("Before", "Structure")[i]
                count = p.evaluate(
                    "comparisonStrokes.length" if i == 0 else "strokes.length"
                )
                draw.text(
                    (x + 8, 16),
                    f"{name}  /  {count} strokes",
                    fill="#174a43",
                    font=font,
                )
        sheet.save(folder / "compare.png")
        p.click("#brow")
        assert p.evaluate("strokes[selection].gaps.length===2")
        p.screenshot(path=folder / "brow.png")
        p.click("#axes")
        p.evaluate("window.originalCut=surface.toDataURL()")
        p.click("#reveal")
        assert p.evaluate("originalCut!==surface.toDataURL()")
        p.click("#reveal")
        assert p.evaluate("originalCut===surface.toDataURL()")
        p.click("#hide")
        assert p.evaluate("hidden && originalCut!==surface.toDataURL()")
        p.click("#clear")
        assert p.evaluate("originalCut===surface.toDataURL()")
        p.screenshot(path=folder / "ink.png")
        p.click("#gap")
        assert p.evaluate("strokes[selection].gaps.length>0")
        p.click("#clear")
        for row in rows:
            k, tag = row["image"], row["mode"]
            if p.input_value("#art") != k:
                p.select_option("#art", k)
            p.select_option("#variant", tag)
            pixels = json.loads(p.evaluate("JSON.stringify(raster(true))"))
            assert len(pixels) == row["strokes"]
            row["active"] = sum(len(q) >= 16 for q in pixels)
            row["multi_region"] = sum(
                measure_parts(np.array(q, dtype=int)) >= 2 for q in pixels
            )
            b64 = p.evaluate("surface.toDataURL().split(',')[1]")
            web = cv2.imdecode(np.frombuffer(base64.b64decode(b64), np.uint8), 0)
            cpu = gray(prefix_for(k, tag).with_suffix(".png"))
            row["web_mae_255"] = round(cv2.absdiff(cpu, web).mean(), 6)
            row["web_overlap"] = overlap(gray(prior / f"inputs/{k}.png"), web)
            print(k, tag, row["web_mae_255"], row["web_overlap"], flush=True)
            assert row["web_mae_255"] < 0.05
            assert abs(row["web_overlap"] - row["overlap"]) < 0.0001
        p.select_option("#art", keys[0])
        p.select_option("#variant", "guard")
        assert not any(r["sharp_merges"] for r in rows if r["mode"] == "guard")
        p.click("#merge")
        assert p.evaluate("model.origins[selection].length === 2")
        assert p.input_value("#compare") == "full"
        p.screenshot(path=out / "merge.png")
        p.click("#clear")
        p.select_option("#compare", "balanced")
        p.click("#eye")
        p.screenshot(path=out / "preview.png")
        x, y = p.evaluate("""()=>{const r=el('c').getBoundingClientRect();
        const s=strokes.find(s=>s.samples.some(p=>Math.hypot(p[0]-cx,p[1]-cy)<50 && p[3]>.8))
        const q=s.samples.find(p=>Math.hypot(p[0]-cx,p[1]-cy)<50 && p[3]>.8);
        return [r.width*(.5+(q[0]-cx)*zoom/N),r.height*(.5+(q[1]-cy)*zoom/N)]}""")
        p.click("#c", position={"x": x, "y": y})
        assert p.evaluate("selection>=0")
        p.evaluate("window.keep=surface.toDataURL()")
        p.click("#hide")
        assert p.evaluate("hidden && keep!==surface.toDataURL()")
        p.click("#clear")
        assert p.evaluate("!hidden && keep===surface.toDataURL()")
        p.click("#axes")
        p.select_option("#ref", "orig")
        p.set_viewport_size({"width": 390, "height": 830})
        assert p.evaluate("document.documentElement.scrollWidth<=390")
        assert not errors
        browser.close()


def comparison(budget=False):
    columns = [
        "JKL",
        "Bézier Splatting",
        "Brush · balanced",
        "Brush · VMV",
        "Brush · light",
    ]
    if budget:
        columns = [
            "JKL",
            "Brush · 872",
            "600 · auto",
            "600 · guarded",
            "600 · eye priority",
            "560 · auto",
            "520 · auto",
        ]
    canvas = Image.new("RGB", (len(columns) * 448 + 16, 3 * 324 + 66), "#edf1ef")
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.truetype("DejaVuSans.ttf", 21)
    for i, title in enumerate(columns):
        draw.text((14 + i * 448, 16), title, fill="#1d3933", font=font)
    for j, k in enumerate(keys):
        ref = prior / f"inputs/{k}.png"
        x, y = eyes[k]
        if budget:
            files = [ref] + [
                out / f"{k}-{tag}.png"
                for tag in ("balanced", "compact", "guard", "focus", "lean", "tiny")
            ]
        else:
            files = [ref, root / f"splat/{k}-gs-web.png"] + [
                out / f"{k}-{tag}.png" for tag in ("balanced", "vmv", "light")
            ]
        for i, file in enumerate(files):
            img = (
                Image.open(file)
                .convert("RGB")
                .crop((x - 110, y - 72, x + 110, y + 72))
                .resize((440, 288), Image.Resampling.BICUBIC)
            )
            canvas.paste(img, (12 + 448 * i, 54 + 324 * j))
            label = (
                k
                if not i
                else "eye  "
                + percent(
                    overlap(
                        gray(ref)[y - 72 : y + 72, x - 110 : x + 110],
                        gray(file)[y - 72 : y + 72, x - 110 : x + 110],
                    )
                )
            )
            draw.text((14 + 448 * i, 345 + 324 * j), label, fill="#176a5a", font=font)
    canvas.save(out / ("budget-eyes.png" if budget else "eyes.png"))


if __name__ == "__main__":
    rows = prepare()
    verify(rows)
    comparison()
    comparison(True)
    with (here / "metrics/brush-gauss.csv").open("w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(dict.fromkeys(k for r in rows for k in r)),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)
    with ZipFile(out / "paths.zip", "w", ZIP_DEFLATED) as z:
        for k in keys:
            for tag in ["full", "balanced", "light", "vmv", *configs, *structural]:
                for ext in ("brush", "paint"):
                    name = f"{k}-{tag}.{ext}"
                    z.write((folder if tag in structural else out) / name, name)
    with ZipFile(folder / "paths.zip", "w", ZIP_DEFLATED) as z:
        for k in keys:
            for tag in structural:
                for ext in ("brush", "paint"):
                    name = f"{k}-{tag}.{ext}"
                    z.write(folder / name, name)
    for tag in variants:
        subset = [r for r in rows if r["mode"] == tag]
        print(
            tag,
            [sum(r[f] for r in subset) for f in list(rows[0])[2:10]],
            np.mean([r["overlap"] for r in subset]),
            np.mean([r["eye_overlap"] for r in subset]),
            [
                sum(r[f] for r in subset)
                for f in ("merges", "sharp", "sharp_merges", "active", "multi_region")
            ],
        )
