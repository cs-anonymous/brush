"""Independent, unscored viewing trials. Deduplicate identical rendered outputs."""

import json
import csv
import hashlib
from pathlib import Path
from report_tsv import OUT, NAMES, picture

rows = {}
records = list(csv.DictReader((OUT / "light.csv").open()))
for r in records + [
    dict(name="hero", tier=k) for k in ["lost-details", "face5000", "face6000"]
]:
    name = r["name"]
    file = OUT / name / (r["tier"] + ".png")
    key = (name, hashlib.sha256(file.read_bytes()).hexdigest())
    if key in rows:
        rows[key]["label"] += "+" + r["tier"]
    else:
        rows[key] = dict(name=name, label=r["tier"], image=picture(file))
version = hashlib.sha256(str(list(rows)).encode()).hexdigest()[:14]
data = dict(
    rows=list(rows.values()),
    refs={k: picture(OUT / k / "source.png") for k in NAMES},
    names=NAMES,
    version=version,
)
(OUT / "blind.html").write_text(
    Path("blind.template.html")
    .read_text()
    .replace("/*BLIND*/", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
)
print(len(rows), "distinct images")
