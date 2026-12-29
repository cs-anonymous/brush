"""Fit color regions and soft dabs directly to the fixed gallery. No training or source pixels in the vector payload."""

import json
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image, ImageOps
from compress import alpha, b6, out, cv2, np

dest = out.parent / "brush-paint"
here = Path(__file__).resolve().parent
N = 960
cv2.setNumThreads(1)


def color(rgb):
    return "#" + bytes(np.uint8(np.clip(np.rint(rgb), 0, 255))).hex()


def source(folder, d):
    img = Image.open(folder / d["original"]).convert("RGBA")
    rgb = Image.new("RGB", img.size, "white")
    rgb.paste(img, mask=img.getchannel("A"))
    return np.array(
        ImageOps.pad(rgb, (N, N), color="white", method=Image.Resampling.LANCZOS)
    )


def line(src, folder, code=None):
    if code is None:
        code = (folder / "V4.brush").read_text()
    colors = []
    for _, points in b6.decode(alpha.convert(code, True)):
        x, y = np.clip(np.rint(points[:, :2]).astype(int), 0, N - 1).T
        pixels = src[y, x]
        colors.append(color(pixels[np.argsort(pixels.mean(1))[len(x) // 4]]))
    ink = cv2.resize(
        cv2.imread(str(folder / "clean.png"), 0), (N, N), interpolation=cv2.INTER_AREA
    )
    gray = cv2.cvtColor(src, cv2.COLOR_RGB2GRAY)
    # Remove narrow valleys, leaving broad dark materials in place.
    valley = (
        cv2.morphologyEx(
            gray, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        )
        - gray
    )
    mask = ((cv2.dilate(255 - ink, np.ones((3, 3), "u1")) > 36) & (valley > 12)).astype(
        "u1"
    )
    return code, colors, cv2.inpaint(src, mask, 3, cv2.INPAINT_NS)


def regions(img, palette):
    smooth = cv2.bilateralFilter(img, 7, 26, 4)
    pal = Image.fromarray(smooth).quantize(
        palette, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE
    )
    lut = np.array(pal.getpalette(), dtype="u1").reshape(-1, 3)
    ids = np.asarray(pal)
    # Filter palette speckles by local votes, not by palette index.
    best = np.zeros_like(ids)
    labels = ids.copy()
    for i in range(len(lut)):
        active = (ids == i).astype("u1")
        score = cv2.boxFilter(active, -1, (3, 3), normalize=False) + active
        use = score > best
        labels[use] = i
        best[use] = score[use]
    return labels, lut


def shapes_for(ids, lut, minimum, tol):
    # Paint whole exteriors largest first. Enclosed regions overwrite their host.
    shapes = []
    for i, rgb in enumerate(lut):
        rings, _ = cv2.findContours(
            (ids == i).astype("u1"), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE
        )
        for c in rings:
            area = -cv2.contourArea(c, oriented=True)
            if area < minimum:
                continue
            shape = cv2.approxPolyDP(c, tol, True).reshape(-1, 2)
            if len(shape) > 2:
                shapes.append((area, shape, rgb))
    return sorted(shapes, key=lambda e: -e[0])


def fills_for(img):
    coarse = cv2.resize(img, (160, 160), interpolation=cv2.INTER_AREA)
    ids, lut = regions(coarse, 24)
    ids = cv2.resize(ids, (N, N), interpolation=cv2.INTER_NEAREST)
    shapes = shapes_for(ids, lut, 6, 3.2)
    shapes += shapes_for(*regions(img, 96), 5, 0.85)
    bg = lut[np.bincount(ids.ravel()).argmax()]
    base = np.empty_like(img)
    base[:] = bg
    fills = [[color(bg), [0, 0, N, 0, N, N, 0, N]]]
    for area, p, rgb in shapes:
        # A round, constant-width dot is cheaper than its contour.
        (x, y), r = cv2.minEnclosingCircle(p)
        if r > 2 and 0.92 < area / (np.pi * r * r) < 1.04 and len(p) >= 5:
            geom = [round(x, 1), round(y, 1), round(r + 0.55, 1)]
            cv2.circle(base, (round(x), round(y)), round(r + 0.55), rgb.tolist(), -1)
        else:
            geom = p.reshape(-1).tolist()
            cv2.fillPoly(base, [p], rgb.tolist())
            cv2.polylines(base, [p], True, rgb.tolist(), 2)
        fills.append([color(rgb), geom])
    # Repair remaining high-contrast gaps with local connected, constant-color patches.
    for cutoff in (58, 35):
        residual = img.astype("f") - base
        for sign in [-1, 1]:
            hot = (sign * residual.mean(2) > cutoff).astype("u1")
            bad, _ = cv2.findContours(hot, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for c in bad:
                if cv2.contourArea(c) < 3:
                    continue
                x, y, w, h = cv2.boundingRect(c)
                p = cv2.approxPolyDP(c, 0.6, True).reshape(-1, 2)
                if len(p) < 3:
                    continue
                m = np.zeros((h, w), "u1")
                cv2.fillPoly(m, [p - [x, y]], 1)
                use = m > 0
                wanted = img[y : y + h, x : x + w][use].astype("f")
                orig = base[y : y + h, x : x + w][use].astype("f")
                rgb = wanted.mean(0)
                if ((wanted - rgb) ** 2).sum() >= 0.68 * ((wanted - orig) ** 2).sum():
                    continue
                base[y : y + h, x : x + w][use] = np.rint(rgb)
                fills.append([color(rgb), p.reshape(-1).tolist()])
    return fills, base


def soft_fit(img, base):
    # Approximate source-over for a Gaussian footprint. Accept only improvements.
    target = img.astype("f")
    canvas = base.astype("f")
    dots = []
    for radius, limit in [(36, 100), (16, 300), (7, 650), (3, 1200)]:
        sigma = radius / 2.6
        step = max(1, radius // 3)
        small = cv2.resize(
            target - canvas, (N // step, N // step), interpolation=cv2.INTER_AREA
        )
        blur = cv2.GaussianBlur(small, (0, 0), sigma / step)
        score = np.linalg.norm(blur, axis=2)
        ys, xs = np.where(
            (score == cv2.dilate(score, np.ones((3, 3), "u1"))) & (score > 5)
        )
        grid = np.arange(-radius, radius + 1, dtype="f")
        kernel = np.exp(-0.5 * (grid[:, None] ** 2 + grid[None, :] ** 2) / sigma**2)
        kernel[kernel < 0.034] = 0
        accepted = 0
        for i in np.argsort(-score[ys, xs]):
            if accepted >= limit:
                break
            x, y = int(xs[i] * step + step // 2), int(ys[i] * step + step // 2)
            a, b = max(0, x - radius), min(N, x + radius + 1)
            u, v = max(0, y - radius), min(N, y + radius + 1)
            w = kernel[
                u - y + radius : v - y + radius, a - x + radius : b - x + radius, None
            ]
            src = target[u:v, a:b]
            dst = canvas[u:v, a:b]
            err = src - dst
            # For fixed alpha, solve RGB in least squares.
            denom = (w * w).sum()
            c0 = (dst * w * w).sum((0, 1)) / denom
            delta = (err * w).sum((0, 1)) / denom
            opacity = min(0.94, max(0.16, float(abs(delta).max()) / 110))
            rgb = np.clip(c0 + delta / opacity, 0, 255)
            change = (rgb - dst) * w * opacity
            if float((change * (2 * err - change)).sum()) < denom * 32:
                continue
            dst += change
            dots.append([color(rgb), x, y, radius, round(opacity * 255)])
            accepted += 1
    return dots


def one(d):
    folder = out / str(d["id"])
    to = dest / folder.name
    to.mkdir(exist_ok=True)
    src = source(folder, d)
    code, colors, img = line(src, folder)
    fills, base = fills_for(img)
    dots = soft_fit(img, base)
    project = dict(size=N, line=code, colors=colors, fill=fills, soft=dots)
    pack = json.dumps(project, separators=(",", ":"))
    (to / "project.js").write_text("show(" + folder.name + "," + pack + ")")
    Image.fromarray(src).save(to / "reference.png")
    Image.fromarray(src).resize((116, 116), Image.Resampling.LANCZOS).save(
        to / "thumb.jpg", quality=88
    )
    info = {k: d[k] for k in ["id", "artist", "game", "source", "strokes"]}
    w, h = d["dimensions"]
    info["content"] = [round(N * w / max(w, h)), round(N * h / max(w, h))]
    info["bytes"] = len(pack)
    info["fills"] = len(fills)
    info["soft"] = len(dots)
    assert len(colors) == d["strokes"]
    print(d["id"], len(pack), flush=True)
    return info


def page(rows):
    report = dest / "report.json"
    if report.exists():
        scores = {item["id"]: item["scores"] for item in json.loads(report.read_text())}
        rows = [dict(row, scores=scores[row["id"]]) for row in rows]
    engine = (here / "renderer.js").read_text().split("// Only the viewport")[0]
    data = json.dumps(rows, ensure_ascii=False).replace("<", r"\u003c")
    (dest / "index.html").write_text(
        (here / "paint.html")
        .read_text()
        .replace("/*ENGINE*/", engine)
        .replace("/*DATA*/", data)
    )


if __name__ == "__main__":
    dest.mkdir(exist_ok=True)
    if "--page" not in sys.argv:
        (dest / "report.json").unlink(missing_ok=True)
        rows = json.loads((out / "manifest.json").read_text())
        assert len(rows) == len({d["id"] for d in rows}) == 32
        with ProcessPoolExecutor(6) as pool:
            result = list(pool.map(one, rows))
        (dest / "manifest.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2)
        )
    data = json.loads((dest / "manifest.json").read_text())
    if (here / "paint.html").exists():
        page(data)
    if "--zip" in sys.argv:
        with zipfile.ZipFile(dest.with_suffix(".zip"), "w", zipfile.ZIP_DEFLATED) as z:
            for name in ["index.html", "manifest.json", "report.json"]:
                z.write(dest / name, name)
            for d in data:
                for n in ["project.js", "reference.png", "thumb.jpg"]:
                    name = str(d["id"]) + "/" + n
                    z.write(dest / name, name)
