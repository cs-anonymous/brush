"""Group visible V4 faces, infer local occlusion and fit smooth paints."""

from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import json
import shutil
import sys
import zipfile

from PIL import Image
from paint import here, out, cv2, np, alpha, b6, line, color, N

src = out.parent / "brush-shared"
dest = out.parent / "brush-layered"


def rgb(c):
    return np.frombuffer(bytes.fromhex(c[1:]), "u1").astype(float)


def ownership(obj):
    # Reference raster for fitting only. Do not bake it into the project.
    nodes = np.array(obj["nodes"]) / obj["grid"]
    curves = []
    for _, p in b6.decode(alpha.convert(obj["stroke"]["b6a"], True)):
        p = p[:, :2]
        d = np.r_[0, np.linalg.norm(np.diff(p, axis=0), axis=1).cumsum()]
        curves.append((p, d * 1e6 / max(d[-1], 1e-10)))
    edges = []
    for a, b, *args in obj["edges"]:
        if len(args) == 3:
            k, t, u = args
            p, d = curves[k]
            inside = p[(d > min(t, u)) & (d < max(t, u))]
            if t > u:
                inside = inside[::-1]
        else:
            inside = np.array(args).reshape(-1, 2) / obj["grid"]
        edges.append(np.vstack([nodes[a], inside, nodes[b]]))
    owner = np.full((N * 3, N * 3), -1, "i")
    contacts = defaultdict(float)
    nbr = [set() for _ in obj["fill"]]
    uses = {}
    for i, (_, rings, *_) in enumerate(obj["fill"]):
        loops = []
        for ring in rings:
            parts = []
            for sign in ring:
                k = abs(sign) - 1
                p = edges[k]
                parts.append(p if sign > 0 else p[::-1])
                if k in uses:
                    j = uses[k]
                    nbr[i].add(j)
                    nbr[j].add(i)
                    if len(obj["edges"][k]) == 5:
                        contacts[j, i] += np.linalg.norm(
                            np.diff(p, axis=0), axis=1
                        ).sum()
                uses[k] = i
            loops.append(np.rint(np.vstack(parts) * 3 - 0.5).astype("i"))
        cv2.fillPoly(owner, loops, i)
    return owner[1::3, 1::3].copy(), contacts, nbr


def spans(owner):
    # A / B / C or A / B / A along a scanline. Preserve ordered endpoints.
    for vertical, labels in enumerate((owner, owner.T)):
        y, x = np.nonzero(np.diff(labels, axis=1))
        x += 1
        valid = (y[1:] == y[:-1]) & ((x[1:] - x[:-1]) <= 42)
        start = x[:-1][valid]
        stop = x[1:][valid]
        y = y[:-1][valid]
        a, b, c = labels[y, start - 1], labels[y, start], labels[y, stop]
        left = labels[y, np.maximum(start - 3, 0)]
        right = labels[y, np.minimum(stop + 2, labels.shape[1] - 1)]
        ok = (a >= 0) & (c >= 0) & (b >= 0) & (a == left) & (c == right)
        for row in np.column_stack((a, b, c, y, start, stop))[ok].tolist():
            yield vertical, *row


def corridors(owner, lab, nbr):
    # Require a consistent band, limited width and contrast across the occluder.
    groups = defaultdict(list)
    for vertical, a, b, c, y, start, stop in spans(owner):
        if a == c or b not in nbr[a] or b not in nbr[c]:
            continue
        groups[a, c, b, vertical].append((y, start, stop))
    best = {}
    for (a, c, b, v), runs in groups.items():
        if len(runs) < 5:
            continue
        diff = np.linalg.norm(lab[a] - lab[c])
        contrast = min(np.linalg.norm(lab[a] - lab[b]), np.linalg.norm(lab[c] - lab[b]))
        if diff > 12 or contrast < max(9, 1.35 * diff):
            continue
        t = np.array(runs)
        breaks = (np.diff(t[:, 0]) != 1) | (
            np.abs(np.diff(t[:, 1:], axis=0)).max(1) > 5
        )
        for seg in np.split(t, np.flatnonzero(breaks) + 1):
            h = len(seg)
            if h < 5:
                continue
            w = float(np.mean(seg[:, 2] - seg[:, 1]))
            if h < 0.85 * w:
                continue
            score = h * min(w, 12) ** 0.5 / (1 + diff / 6)
            key = (min(a, c), max(a, c), b)
            if key in best and best[key][0] >= score:
                continue
            # A simple polygon, subsequently intersected with B's actual path.
            sides = []
            for j, pad in [(1, -2), (2, 2)]:
                p = np.column_stack((seg[:, j] + pad, seg[:, 0] + 0.5))
                p[0, 1] -= 0.5
                p[-1, 1] += 0.5
                p = cv2.approxPolyDP(p.astype("f"), 1, False).reshape(-1, 2)
                sides.append(p[:, ::-1] if v else p)
            poly = np.vstack([sides[0], sides[1][::-1]]).ravel().tolist()
            best[key] = (score, poly)
    return best


def grouping(owner, colors, contacts, nbr):
    lab = cv2.cvtColor(np.array(colors, "f")[None] / 255, cv2.COLOR_RGB2Lab)[0]
    area = np.bincount(owner[owner >= 0], minlength=len(colors))
    channels = corridors(owner, lab, nbr)
    candidates = [
        (score, a, c, b, poly) for (a, c, b), (score, poly) in channels.items()
    ]
    for (a, c), length in contacts.items():
        d = np.linalg.norm(lab[a] - lab[c])
        if d <= 9 and length >= 4:
            candidates.append((length / (1 + d / 4), a, c, -1, None))
    # Avoid transitive colour drift. Require all members to remain close.
    ids = list(range(len(colors)))
    parts = {i: [i] for i in ids}
    links = []
    for score, a, c, b, poly in sorted(candidates, reverse=True):
        u, v = ids[a], ids[c]
        if min(area[a], area[c]) < 12 or (b >= 0 and ids[b] in (u, v)):
            continue
        if u != v:
            if len(parts[u]) + len(parts[v]) > 12:
                continue
            if np.linalg.norm(lab[parts[u], None] - lab[parts[v]], axis=2).max() > 13:
                continue
            if any({ids[i], ids[j]} == {u, v} for i, j, _, _, _ in links):
                continue
            u, v = min(u, v), max(u, v)
            for i in parts[v]:
                ids[i] = u
            parts[u].extend(parts.pop(v))
        if b >= 0:
            links.append((a, b, poly, score, c))
    # Restrict guessed depth to two planes. A front cannot be a base.
    back = set()
    front = set()
    bridges = []
    by_front = {}
    for a, b, poly, score, c in links:
        if b in by_front and by_front[b] != ids[a]:
            continue
        if ids[b] in back or ids[a] in front:
            continue
        by_front[b] = ids[a]
        back.add(ids[a])
        front.add(ids[b])
        bridges.append([a, b, poly, c])
    # Completely surrounded inserts can use their parent as a full underpaint.
    frame = set(
        np.unique(
            owner[
                (
                    cv2.erode(
                        owner.astype("f"),
                        None,
                        borderType=cv2.BORDER_CONSTANT,
                        borderValue=-1,
                    )
                    < 0
                )
            ]
        )
    )
    for b, ns in enumerate(nbr):
        if len(ns) != 1 or area[b] < 10:
            continue
        a = next(iter(ns))
        if ids[a] == ids[b] or ids[b] in back or ids[a] in front:
            continue
        if area[a] < area[b] * 2 or np.linalg.norm(lab[a] - lab[b]) < 10:
            continue
        if b in frame:
            continue
        back.add(ids[a])
        front.add(ids[b])
        bridges.append([a, b, []])
    return [sorted(g) for g in parts.values() if len(g) > 1], bridges


def supported(owner, bridges):
    # A narrow contact with a large background is weak occlusion evidence.
    # Retain the reversible colour link but do not create a depth relation.
    masks = defaultdict(list)
    for a, b, p, *_ in bridges:
        if p:
            masks[b].append(p)
    aa = 0
    nn = 0
    accepted = set()
    almost = 0
    for b, polys in masks.items():
        y, x = np.where(owner == b)
        if not len(x):
            continue
        mask = np.zeros(owner.shape, "u1")
        for poly in polys:
            cv2.fillPoly(mask, [np.rint(poly).astype("i").reshape(-1, 2)], 1)
        n = int(mask[y, x].sum())
        if n < 0.15 * len(x):
            continue
        aa += len(x)
        nn += n
        almost += int(n >= 0.9 * len(x))
        accepted.add(b)
    return [e for e in bridges if not e[2] or e[1] in accepted], dict(
        fronts=len(accepted), covered=nn, area=aa, almost=almost
    )


def load(row):
    k = str(row["id"])
    obj = json.loads((src / k / "60000.js").read_text().split(",", 2)[2][:-1])
    owner, contacts, nbr = ownership(obj)
    colors = [rgb(f[0]) for f in obj["fill"]]
    groups, bridges = grouping(owner, colors, contacts, nbr)
    return obj, owner, groups, bridges


def prediction(f, xy):
    if len(f) < 3:
        return np.broadcast_to(rgb(f[0]), (len(xy), 3))
    x, y, u, v, *stops = f[2]
    d = np.array([u - x, v - y])
    t = np.clip((xy - [x, y]) @ d / (d @ d), 0, 1)
    levels = np.stack([rgb(c) for c in stops])
    return np.column_stack(
        [np.interp(t, np.linspace(0, 1, len(levels)), c) for c in levels.T]
    )


def multistop(f, xy, target, w):
    # Axial piecewise linear RGB, with uniformly spaced colour stops.
    # Preserve original stops when the added parameters offer little gain.
    mu = np.average(xy, weights=w, axis=0)
    x = xy - mu
    cov = x.T @ (w[:, None] * x)
    axes = [np.linalg.eigh(cov)[1][:, -1]]
    if len(f) == 3:
        a, b, c, d, *_ = f[2]
        axes.insert(0, np.array([c - a, d - b]) / np.hypot(c - a, d - b))
    else:
        axes.append(axes[0][::-1] * [-1, 1])

    def loss(pred):
        err = np.abs(pred - target)
        return w @ (err**2 + 12 * err).sum(1)

    best = loss(prediction(f, xy))
    winner = None
    for axis in axes:
        t = x @ axis
        a, b = np.quantile(t, [0.015, 0.985])
        if b - a < 14:
            continue
        for n in [3, 5]:
            if (b - a) / (n - 1) < 6:
                continue
            z = np.clip((t - a) / (b - a), 0, 1) * (n - 1)
            basis = np.maximum(0, 1 - abs(z[:, None] - np.arange(n)))
            gram = basis.T @ (w[:, None] * basis)
            if min(gram.diagonal()) < 1:
                continue
            controls = np.linalg.solve(gram, basis.T @ (w[:, None] * target))
            controls = np.clip(np.rint(controls), 0, 255)
            score = loss(basis @ controls) + max(12000, 10 * w.sum()) * (n - 2) ** 0.7
            if score < best:
                best = score
                winner = [
                    *(mu + a * axis).round(1),
                    *(mu + b * axis).round(1),
                    *map(color, controls),
                ]
    if winner:
        f[2:] = [winner]


def lights(xy, target, w, pred):
    # Fit clipped radial source-over paints with smoothstep opacity.
    # A point and its radius define a basis; no pixel data are saved.
    result = []
    n = len(xy)
    span = np.ptp(xy, axis=0)
    radius = min(135.0, max(9.0, np.linalg.norm(span) * 0.46))
    for k in range(min(3, 1 + n // 1000)):
        delta = target - pred
        err = (delta * delta).sum(1)
        if w @ err < 36000:
            break
        # Find coherent residuals in blocks, not individual outlier pixels.
        block = np.clip(int(radius * 0.22), 5, 22)
        bins = (xy // block).astype(int) @ [1024, 1]
        _, ix = np.unique(bins, return_inverse=True)
        ix = ix.ravel()
        total = np.bincount(ix, w)

        def mean(vals):
            return np.stack([np.bincount(ix, w * v) / total for v in vals.T], axis=1)

        score = np.linalg.norm(mean(delta), axis=1) * np.minimum(total, block**2) ** 0.4
        centers = mean(xy)[np.argsort(-score)[:6]]
        if k == 0:
            centers = np.vstack((centers, np.average(xy, weights=w, axis=0)))
        radii = np.unique(np.round(np.geomspace(7, radius, 6), 1))
        centers = np.round(centers, 1)
        points = np.repeat(centers, len(radii), axis=0)
        sizes = np.tile(radii, len(centers))
        d = np.hypot(xy[:, 0, None] - points[:, 0], xy[:, 1, None] - points[:, 1])
        t = np.maximum(0, 1 - d / sizes)
        basis = t * t * (3 - 2 * t)
        weight = basis * w[:, None]
        den = (basis * weight).sum(0)
        num = weight.T @ delta
        gain = np.sum(num * num, axis=1) / np.maximum(0.001, den)
        gain[den < 10] = 0
        best = max(27000.0, n * 6)
        choice = None
        for j in np.argsort(-gain)[:4]:
            if gain[j] <= best:
                break
            h = basis[:, j, None]
            anchor = (h * h * w[:, None]).T @ pred / den[j]
            for alpha8 in [70, 170, 255]:
                opacity = alpha8 / 255
                c = np.clip(np.rint(anchor[0] + num[j] / den[j] / opacity), 0, 255)
                change = (c - pred) * h * opacity
                reduce = w @ (change * (2 * delta - change)).sum(1)
                if reduce > best:
                    best = reduce
                    choice = ([*points[j], sizes[j], color(c), alpha8], pred + change)
        if choice is None:
            break
        dot, pred = choice
        result.append(dot)
    return result


def smooth(obj, owner, img):
    # Keep the same geometry. Sample only visible pixels and de-emphasize rims.
    mask = cv2.erode(owner.astype("f"), None) == cv2.dilate(owner.astype("f"), None)
    order = np.argsort(owner.ravel(), kind="stable")
    sizes = np.bincount(owner.ravel() + 1, minlength=len(obj["fill"]) + 1)
    dots = {}
    for i, (f, ix) in enumerate(
        zip(obj["fill"], np.split(order, sizes.cumsum()[:-1])[1:])
    ):
        if len(ix) < 160:
            continue
        if len(ix) > 6000:
            ix = ix[np.linspace(0, len(ix) - 1, 6000).astype(int)]
        y, x = np.divmod(ix, owner.shape[1])
        xy = np.column_stack([x, y]) + 0.5
        target = img[y, x].astype(float)
        residual = target - prediction(f, xy)
        w = (0.18 + 0.82 * mask[y, x]) / np.sqrt(1 + np.mean(residual**2, axis=1) / 324)
        if w.sum() < 100:
            continue
        multistop(f, xy, target, w)
        if len(ix) < 400:
            continue
        extra = lights(xy, target, w, prediction(f, xy))
        if extra:
            dots[i] = extra
    return dots


def together(obj, owner, img, groups, dots):
    # Test a single paint on the UNION of each group's visible regions.
    # Keep local recipes when a common field would erase a small detail.
    order = np.argsort(owner.ravel(), kind="stable")
    sizes = np.bincount(owner.ravel() + 1, minlength=len(obj["fill"]) + 1)
    pixels = np.split(order, sizes.cumsum()[:-1])[1:]
    mask = cv2.erode(owner.astype("f"), None) == cv2.dilate(owner.astype("f"), None)
    merged = []
    for members in groups:
        slices = [pixels[j] for j in members]
        if any(len(ix) < 12 for ix in slices):
            continue
        slices = [
            ix[np.linspace(0, len(ix) - 1, min(len(ix), 1800)).astype(int)]
            for ix in slices
        ]
        ix = np.concatenate(slices)
        y, x = np.divmod(ix, owner.shape[1])
        xy = np.column_stack([x, y]) + 0.5
        target = img[y, x].astype(float)
        rows = np.cumsum([0] + list(map(len, slices)))
        old = np.empty_like(target)
        for j, a, b in zip(members, rows, rows[1:]):
            coords = xy[a:b]
            old[a:b] = prediction(obj["fill"][j], coords)
            for cx, cy, r, c, al in dots.get(j, []):
                t = np.maximum(0, 1 - np.linalg.norm(coords - [cx, cy], axis=1) / r)
                old[a:b] += (rgb(c) - old[a:b]) * (t * t * (3 - 2 * t) * al / 255)[
                    :, None
                ]
        w = (0.2 + 0.8 * mask[y, x]) / np.sqrt(
            1 + np.mean((target - old) ** 2, axis=1) / 324
        )
        fit = [color(np.average(target, weights=w, axis=0)), None]
        multistop(fit, xy, target, w)
        pred = prediction(fit, xy)
        extra = lights(xy, target, w, pred) if len(ix) >= 400 else []
        for cx, cy, r, c, al in extra:
            t = np.maximum(0, 1 - np.linalg.norm(xy - [cx, cy], axis=1) / r)
            pred = pred + (rgb(c) - pred) * (t * t * (3 - 2 * t) * al / 255)[:, None]
        cost = np.mean((pred - target) ** 2 - (old - target) ** 2, axis=1)
        if np.average(cost, weights=w) > 10 or any(
            np.average(cost[a:b], weights=w[a:b]) > 40 for a, b in zip(rows, rows[1:])
        ):
            continue
        merged.append(members)
        for j in members:
            f = obj["fill"][j]
            f[0] = fit[0]
            f[2:] = fit[2:]
            dots.pop(j, None)
        if extra:
            dots[members[0]] = extra
    return merged


def dump(obj):
    return json.dumps(obj, separators=(",", ":"), allow_nan=False, ensure_ascii=False)


def run(row):
    obj, owner, groups, bridges = load(row)
    bridges, coverage = supported(owner, bridges)
    key = str(row["id"])
    ref = src / key
    folder = dest / key
    folder.mkdir(exist_ok=True)
    for filename in ["reference.png", "thumb.jpg"]:
        shutil.copyfile(ref / filename, folder / filename)
    img = np.asarray(Image.open(ref / "reference.png").convert("RGB"))
    _, _, clean = line(img, out / key)
    original = [[c, *axis] for c, _, *axis in obj["fill"]]
    dots = smooth(obj, owner, clean)
    # All editable state belongs to the project; comparison colours are separate.
    shared = together(obj, owner, clean, groups, dots)
    obj.update(compound=shared, groups=groups, under=bridges, radial=dots)
    for members in shared:
        for j in members[1:]:
            obj["fill"][j] = [None, obj["fill"][j][1]]
    pack = dump(obj)
    (folder / "project.js").write_text(f"layered({key},{pack},{dump(original)})")
    secondary = {i for g in shared for i in g[1:]}
    recipes = [f for i, f in enumerate(obj["fill"]) if i not in secondary]
    stats = dict(
        **coverage,
        id=row["id"],
        game=row["game"],
        artist=row["artist"],
        content=row["content"],
        source=row["source"],
        faces=len(obj["fill"]),
        compound=len(shared),
        saved=sum(len(g) - 1 for g in shared),
        groups=len(groups),
        linked=sum(map(len, groups)),
        bridges=sum(bool(p) for a, b, p, *_ in bridges),
        islands=sum(not p for a, b, p, *_ in bridges),
        linear=sum(len(f) == 3 and len(f[2]) == 6 for f in recipes),
        multi=sum(len(f) == 3 and len(f[2]) > 6 for f in recipes),
        radial=len(dots),
        points=sum(map(len, dots.values())),
        baseBytes=row["options"][-1]["bytes"],
        bytes=len(pack.encode()),
    )
    print(
        key,
        stats["groups"],
        stats["bridges"],
        stats["multi"],
        stats["points"],
        flush=True,
    )
    return stats


def page():
    rows = json.loads(
        (
            dest
            / ("report.json" if (dest / "report.json").exists() else "manifest.json")
        ).read_text()
    )
    engine = (here / "renderer.js").read_text().split("// Only the viewport")[0]
    html = (
        (here / "layered.html")
        .read_text()
        .replace("/*ENGINE*/", engine)
        .replace("/*DATA*/", dump(rows).replace("<", r"\u003c"))
    )
    (dest / "index.html").write_text(html)


def package():
    rows = json.loads((dest / "report.json").read_text())
    with (dest / "results.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        keys = [
            "id",
            "game",
            "faces",
            "groups",
            "linked",
            "compound",
            "saved",
            "fronts",
            "covered",
            "area",
            "almost",
            "bridges",
            "islands",
            "linear",
            "multi",
            "radial",
            "points",
            "baseBytes",
            "bytes",
        ]
        metrics = [
            (v, k)
            for v in ["baseline", "layers", "axial", "score"]
            for k in ["psnr", "mae"]
        ]
        writer.writerow(keys + [v + "_" + k for v, k in metrics])
        for r in rows:
            writer.writerow([r[k] for k in keys] + [r[v][k] for v, k in metrics])
    with zipfile.ZipFile(dest.with_suffix(".zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for name in ["index.html", "report.json", "results.csv", "manifest.json"]:
            z.write(dest / name, name)
        for row in rows:
            for name in ["reference.png", "thumb.jpg", "project.js"]:
                file = dest / str(row["id"]) / name
                z.write(file, file.relative_to(dest))


if __name__ == "__main__":
    dest.mkdir(exist_ok=True)
    if "--page" not in sys.argv and "--zip" not in sys.argv:
        data = json.loads((src / "manifest.json").read_text())
        assert len(data) == 32
        (dest / "report.json").unlink(missing_ok=True)
        with ProcessPoolExecutor(8) as pool:
            rows = list(pool.map(run, data))
        (dest / "manifest.json").write_text(
            json.dumps(rows, indent=2, ensure_ascii=False)
        )
    if (here / "layered.html").exists():
        page()
    if "--zip" in sys.argv:
        package()
