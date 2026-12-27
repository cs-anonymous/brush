"""Verify every saved final drawing against its source and reference metrics."""

from concurrent.futures import ProcessPoolExecutor
import json
import hashlib
from compress import alpha, tsv, out, experiment, coverage, cv2, np


def check(item):
    d = out / str(item["id"])
    assert (
        hashlib.sha256((d / item["original"]).read_bytes()).hexdigest()
        == item["input_sha256"]
    )
    raw = (d / "V4.brush").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == item["sha256"]
    text = raw.decode()
    assert len(text.splitlines()) == item["strokes"] + 2
    assert (
        len((d / "extracted.brush").read_text().splitlines())
        == item["denseStrokes"] + 2
    )
    expanded = alpha.convert(text, True)
    assert alpha.convert(expanded) == text
    assert len(experiment.enc.encode(text)) == item["tokens"]
    render = tsv.image(expanded)[:, :, 0]
    ref = cv2.resize(
        coverage(d / "clean.png"), (960, 960), interpolation=cv2.INTER_AREA
    )
    y = 1 - render.astype(float) / 255
    score = 2 * np.minimum(ref, y).sum() / (ref.sum() + y.sum())
    assert abs(score - item["dice"]) < 1e-9
    for path, n in item["sizes"].items():
        assert (d / path).stat().st_size == n
    for js, brush in [("v4", "V4"), ("extracted", "extracted")]:
        encoded = (d / (js + ".js")).read_text().split(",", 1)[1][:-1]
        assert json.loads(encoded).encode() == (d / (brush + ".brush")).read_bytes()
    print(d.name, "OK", flush=True)


if __name__ == "__main__":
    data = json.loads((out / "manifest.json").read_text())
    assert len(data) == 32
    with ProcessPoolExecutor(6) as pool:
        list(pool.map(check, data))
    print("verified", len(data))
