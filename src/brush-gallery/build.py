"""Rebuild the fixed V4 gallery without modifying the unfiltered source cache."""

from pathlib import Path
from clean_input import out, root, faces
from compress import tsv, alpha, coverage, cv2, np, experiment
from PIL import Image
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import zipfile
import sys
import shutil

here = Path(__file__).resolve().parent
stages = {
    "clean.png": "line.png",
    "extracted.brush": "dense.brush",
    "V4.brush": "V4.brush",
}


def record(k):
    folder = out / k
    item = json.loads((folder / "info.json").read_text())
    assert str(item["id"]) == k
    for dest, src in stages.items():
        shutil.copyfile(root / k / src, folder / dest)
    names = [item["original"], "line.png", *stages]
    item["sizes"] = {n: (folder / n).stat().st_size for n in names}
    item["input_sha256"] = hashlib.sha256(
        (folder / item["original"]).read_bytes()
    ).hexdigest()
    for n in names[:3]:
        with Image.open(folder / n) as im:
            im.load()
            if n == item["original"]:
                item["dimensions"] = im.size
            else:
                assert im.size == (1024, 1024)
    for name, js, fn in [
        ("V4.brush", "v4", "showCode"),
        ("extracted.brush", "extracted", "showDense"),
    ]:
        text = (folder / name).read_text()
        if name == "extracted.brush":
            item["denseStrokes"] = len(text.splitlines()) - 2
        (folder / (js + ".js")).write_text(f"{fn}({k},{json.dumps(text)})")
    code = (folder / "V4.brush").read_text()
    item["version"] = "V4"
    item["strokes"] = len(code.splitlines()) - 2
    item["tokens"] = len(experiment.enc.encode(code))
    item["sha256"] = hashlib.sha256(code.encode()).hexdigest()
    item["mirrored_graph"] = json.loads((root / k / "paths.json").read_text()).get(
        "mirror", False
    )
    ref = cv2.resize(
        coverage(folder / "clean.png"), (960, 960), interpolation=cv2.INTER_AREA
    )
    ink = 1 - tsv.image(alpha.convert(code, True))[:, :, 0].astype(float) / 255
    item["dice"] = float(2 * np.minimum(ref, ink).sum() / (ref.sum() + ink.sum()))
    return item


def build():
    with ProcessPoolExecutor(6) as pool:
        data = list(pool.map(record, faces))
    assert len({d["input_sha256"] for d in data}) == 32
    manifest = out / "manifest.json"
    if manifest.exists() and len(json.loads(manifest.read_text())) == 116:
        shutil.copyfile(manifest, out / "baseline-116.json")
    manifest.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    page = (
        (here / "viewer.html")
        .read_text()
        .replace("/*ENGINE*/", (here / "renderer.js").read_text())
        .replace(
            "/*DATA*/", json.dumps(data, ensure_ascii=False).replace("<", r"\u003c")
        )
    )
    (out / "index.html").write_text(page)
    (out / "README.txt").write_text(
        "解压后打开 index.html。固定 32 张，01 原图，02 Lineart Fine 提线与像素清洗，03 从清洗稿提取的 VMV B2 与 V4 精简 B6A。两个开关独立预览。B2 源码内嵌在 extracted.js，页面可下载。独立包按编号命名，均为 V4。仅供本地研究。插画权利归原作者，来源见 manifest.json。"
    )
    print(len(data), sum(d["strokes"] for d in data))
    if "--zip" in sys.argv:
        with (
            zipfile.ZipFile(
                out.parent / "brush-only.zip", "w", zipfile.ZIP_DEFLATED
            ) as small,
            zipfile.ZipFile(out.with_suffix(".zip"), "w", zipfile.ZIP_DEFLATED) as full,
        ):
            for name in ["manifest.json", "README.txt"]:
                for z in (small, full):
                    z.write(out / name, name)
            full.write(out / "index.html", "index.html")
            for k, d in zip(faces, data, strict=True):
                small.write(out / k / "V4.brush", k + ".brush")
                for name in [*d["sizes"], "thumb.jpg", "v4.js", "extracted.js"]:
                    if name != "extracted.brush":
                        full.write(out / k / name, k + "/" + name)


if __name__ == "__main__":
    build()
