"""Assemble an offline editor and a portable decoder with B4 and B3 scores."""

from pathlib import Path
import json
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
files = {
    k: dict(
        title=v,
        b4=(root / "scores" / f"{k}.brush").read_text(),
        smooth=(root.parent / "smooth" / f"{k}.brush").read_text(),
    )
    for k, v in titles.items()
}
(root / "index.html").write_text(
    (root.parent / "viewer.template")
    .read_text()
    .replace("__DATA__", json.dumps(files, ensure_ascii=False))
)
with zipfile.ZipFile(root / "B4.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for pat in ("index.html", "README.md", "profile.png", "*.csv", "scores/*.brush"):
        for file in root.glob(pat):
            z.write(file, file.relative_to(root))
    for name in ["b4.py", "b3.py", "tsv.py", "brush.py"]:
        z.write(root.parents[3] / "brush" / name, name)
