"""Build portable W/O/G scores and editor."""

import json
from pathlib import Path
import zipfile

root = Path(__file__).resolve().parent
titles = {
    "8676015": "绝区零 · 星见雅",
    "yae": "原神 · 八重神子",
    "9344357": "原神 · 三格插画",
    "9775430": "鸣潮 · 椿与漂泊者",
    "12595683": "终末地 · 角色立绘",
    "12399251": "原神 · 双人近景",
    "8653296": "绝区零 · 对话漫画",
    "photo": "NASA · 宇航员",
}
files = {}
for k, title in titles.items():
    ref = (root.parent / "b5/scores" / f"{k}.brush").read_text().splitlines()[2:]
    files[k] = {
        "title": title,
        "ref": [line.split("\t")[0] for line in ref],
        **{
            str(b): (root / d / f"{k}.brush").read_text()
            for b, d in [(26, "scores"), (20, "base20")]
        },
    }
(root / "index.html").write_text(
    (root / "viewer.template")
    .read_text()
    .replace("__DATA__", json.dumps(files, ensure_ascii=False))
)
with zipfile.ZipFile(root / "B6.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for pat in ("index.html", "README.md", "*.csv", "scores/*.brush", "base20/*.brush"):
        for f in root.glob(pat):
            z.write(f, f.relative_to(root))
    for name in ["b6.py", "b5.py", "b4.py", "b3.py", "tsv.py", "brush.py"]:
        z.write(root.parents[3] / "brush" / name, name)
