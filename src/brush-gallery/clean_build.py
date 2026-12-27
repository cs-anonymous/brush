"""Bundle a standalone interactive report and the exact B6A sources."""

from clean_input import out, root, faces
import base64
import json
import zipfile
from pathlib import Path
import numpy as np

here = Path(__file__).parent
stats = json.loads((root / "stats.json").read_text())
data = []
for k in faces:
    d = out / k
    info = json.loads((d / "info.json").read_text())
    source = d / info["original"]
    data.append(
        dict(
            id=k,
            title=info["game"] + " · " + info["artist"] + " · " + k,
            url=info["source"],
            image="data:image/"
            + source.suffix[1:]
            + ";base64,"
            + base64.b64encode(source.read_bytes()).decode(),
            metrics=stats[k],
            code=[(root / k / f"V{i}.brush").read_text() for i in range(6)],
        )
    )
for i in range(6):
    rows = [x["metrics"][i] for x in data]
    print(
        i,
        *[sum(r[col] for r in rows) for col in ("strokes", "short", "bytes", "tokens")],
        np.mean([r["coverage"] for r in rows], 0),
    )
html = (
    (here / "clean_view.html")
    .read_text()
    .replace("/*ENGINE*/", (here / "renderer.js").read_text())
    .replace("/*DATA*/", json.dumps(data).replace("</", "<\\/"))
)
(root / "index.html").write_text(html)
with zipfile.ZipFile(root.with_suffix(".zip"), "w", zipfile.ZIP_DEFLATED) as z:
    for f in [
        root / "index.html",
        root / "stats.json",
        *(root / k / f"V{n}.brush" for k in faces for n in range(6)),
    ]:
        z.write(f, f.relative_to(root))
