"""Measure editable Liu curves in Chrome. Inputs are the three splat_view exports."""

import base64
import csv
import json
from pathlib import Path
import subprocess
import zlib

import cv2
import numpy as np
from playwright.sync_api import sync_playwright
from splat_view import dest, here, keys, prior, overlap

src = Path(__file__).parent
engine = (src / "splat.js").read_text() + (src / "splat_codec.js").read_text()
# Known eye windows in the same 1024-square coordinate system as splat_view.
eyes = dict(zip(keys, [[450, 519], [764, 354], [632, 448]], strict=True))


def measure_parts(indices):
    if len(indices) < 16:
        return 0
    y, x = np.divmod(indices, 1024)
    x -= x.min()
    y -= y.min()
    mask = np.zeros((y.max() + 1, x.max() + 1), np.uint8)
    mask[y, x] = 1
    _, labels = cv2.connectedComponents(cv2.dilate(mask, np.ones((9, 9), np.uint8)))
    return int((np.bincount(labels[y, x]) >= 16).sum())


def analyze():
    subprocess.run(
        ["node", "-", *keys],
        input=engine + (src / "splat_probe.js").read_text(),
        text=True,
        cwd=dest,
        check=True,
    )
    records = {}
    stats = []
    for k in keys:
        rows = json.loads((dest / f"{k}-effects.json").read_text())
        x, y = eyes[k]
        active = []
        for r in rows:
            indices = r.pop("strong")
            yy, xx = np.divmod(np.asarray(indices, dtype=int), 1024)
            r["parts"] = measure_parts(indices)
            r["pixels"] = len(indices)
            r["local"] = int(((abs(xx - x) < 90) & (abs(yy - y) < 40)).sum())
            r["mass"] = round(r["mass"], 7)
            stats.append(dict(image=k, **r))
            if r["pixels"] >= 16:
                active.append(r)

        def demo(white):
            return max(
                (r for r in active if r["white"] == white),
                key=lambda r: r["local"] ** 2 / r["pixels"],
            )["id"]

        records[k] = dict(
            data=base64.b64encode((dest / f"{k}.bin").read_bytes()).decode(),
            eye=eyes[k],
            ink=demo(False),
            white=demo(True),
            keep=[r["id"] for r in rows if r["mass"] >= 1],
        )
        print(
            k,
            "visible",
            len(active),
            "split",
            sum(r["parts"] >= 2 for r in active),
            flush=True,
        )
    write("splat-curves", stats)
    return records


def write(name, rows):
    with (here / "metrics" / (name + ".csv")).open("w") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def render(page, mode, cx=512, cy=512, scale=1, size=1024):
    png = page.evaluate(
        """([mode,cx,cy,s,n])=>{
        const c=document.createElement('canvas')
        c.width=c.height=n
        renderGS(c,false,cx,cy,s,models[mode])
        return c.toDataURL().split(',')[1]
    }""",
        [mode, cx, cy, scale, size],
    )
    return cv2.imdecode(np.frombuffer(base64.b64decode(png), np.uint8), 1)


def mae(a, b):
    return round(float(cv2.absdiff(a, b).mean()), 6)


def test(page, records):
    rows = []
    zoom = []
    edits = []
    page.set_content("<script>" + engine + "</script>")
    for k, record in records.items():
        files, record["stress"] = page.evaluate(
            """(r)=>{
            const P=new Float32Array(Uint8Array.from(atob(r.data),c=>c.charCodeAt(0)).buffer)
            const slim=new Float32Array(r.keep.flatMap(i=>Array.from(P.subarray(i*28,i*28+28))))
            const files={raw:P.buffer,packed:pack(P),pruned:slim.buffer,compact:pack(slim)}
            window.models={}
            for(const [m,buf] of Object.entries(files)){
                const Q=m==='raw'||m==='pruned'?new Float32Array(buf):unpack(buf)
                models[m]=sample(Q)
                files[m]=btoa(String.fromCharCode(...new Uint8Array(buf)))
            }
            const impact=curves=>new Map(contributions(curves).map(l=>[l.curve.id,l]))
            const full=impact(models.raw), reduced=impact(models.raw.filter(c=>r.keep.includes(c.id)))
            let worst=-1
            for(const [id,l] of reduced){
                const a=full.get(id)
                let delta=0
                for(let j=0;j<l.effect.length;j++)delta+=Math.abs(l.effect[j]-a.effect[j])
                if(delta>worst){worst=delta;r.stress=id}
            }
            for(const name of ['ink','white','stress']){
                models[name+'-pruned']=models.pruned.filter(c=>r.keep[c.id]!==r[name])
                models[name+'-compact']=models.compact.filter(c=>r.keep[c.id]!==r[name])
                models[name]=models.raw.filter(c=>c.id!==r[name])
            }
            return [files,r.stress]
        }""",
            record,
        )
        ref = cv2.imread(str(prior / f"inputs/{k}.png"), 0)
        for mode, file in files.items():
            img = render(page, mode)
            if mode == "raw":
                raw = img
                assert np.array_equal(img, cv2.imread(str(dest / f"{k}-gs-web.png")))
            data = base64.b64decode(file)
            packed = mode in ("packed", "compact")
            if packed:
                (dest / f"{k}-{mode}.bgs").write_bytes(data)
            cv2.imwrite(str(dest / f"{k}-{mode}.png"), img)
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            row = dict(
                image=k,
                mode=mode,
                curves=(len(data) - 4) // 52 if packed else len(data) // 112,
                bytes=len(data),
                zlib_bytes=len(zlib.compress(data, 9)),
                jkl_overlap=overlap(ref, gray),
                mae_vs_raw=mae(raw, img),
                changed16=int((cv2.absdiff(raw, img).max(2) >= 16).sum()),
            )
            print(row, flush=True)
            rows.append(row)
        for name in ("ink", "white", "stress"):
            img = render(page, name)
            cv2.imwrite(str(dest / f"{k}-no-{name}.png"), img)
            cut = render(page, name + "-pruned")
            compact = render(page, name + "-compact")
            cv2.imwrite(str(dest / f"{k}-pruned-no-{name}.png"), cut)
            edits.append(
                dict(
                    image=k,
                    probe=name,
                    curve=record[name],
                    changed16=int((cv2.absdiff(img, raw).max(2) >= 16).sum()),
                    pruned_diff16=int((cv2.absdiff(cut, img).max(2) >= 16).sum()),
                    compact_diff16=int((cv2.absdiff(compact, img).max(2) >= 16).sum()),
                    compact_mae=mae(img, compact),
                )
            )
            print(
                name,
                record[name],
                (cv2.absdiff(img, raw).max(2) >= 16).sum(),
                flush=True,
            )
        # Tile so the JS compositor only needs a single 1024-square buffer.
        high = np.empty((4096, 4096, 3), np.uint8)
        for j in range(4):
            for i in range(4):
                high[j * 1024 : (j + 1) * 1024, i * 1024 : (i + 1) * 1024] = render(
                    page, "raw", 128 + 256 * i, 128 + 256 * j, 4
                )
        cv2.imwrite(str(dest / f"{k}-4x.png"), high)
        down = cv2.resize(high, (1024, 1024), interpolation=cv2.INTER_AREA)
        x, y = eyes[k]
        eye = render(page, "raw", x, y, 8, 1024)
        crop = raw[y - 64 : y + 64, x - 64 : x + 64]
        up = cv2.resize(crop, (1024, 1024), interpolation=cv2.INTER_LINEAR)
        cv2.imwrite(str(dest / f"{k}-eye8.png"), eye)
        cv2.imwrite(str(dest / f"{k}-linear8.png"), up)
        row = dict(
            image=k,
            mae_down4_vs_raw=mae(down, raw),
            down4_overlap=overlap(ref, cv2.cvtColor(down, cv2.COLOR_BGR2GRAY)),
            mae_eye8_vs_linear=mae(eye, up),
            mae_eye8_compact_vs_raw=mae(eye, render(page, "compact", x, y, 8)),
        )
        print(row, flush=True)
        zoom.append(row)
    write("splat-edits", edits)
    write("splat-size", rows)
    write("splat-zoom", zoom)


def editor(records):
    for key, r in records.items():
        f = dest / f"{key}-cut.json"
        r["cut"] = json.loads(f.read_text()) if f.exists() else []
    html = (
        (src / "splat_edit.html")
        .read_text()
        .replace("/*ENGINE*/", engine)
        .replace("DATA_JSON", json.dumps(records))
    )
    (dest / "edit.html").write_text(html)


if __name__ == "__main__":
    records = analyze()
    editor(records)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        test(browser.new_page(), records)
        browser.close()
