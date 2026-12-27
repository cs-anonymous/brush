"""Select the strokes of one annotated subtree without modifying the source."""

from pathlib import Path
import hashlib
import json
import sys

here = Path(__file__).resolve().parent
data = json.loads((here / "8676015.semantic.json").read_text())
folder = here.parent / "src/line-art/strokes/compact/b6/pressure/gentle/alpha"
raw = (folder / data["source"]).read_bytes()
if hashlib.sha256(raw).hexdigest() != data["sha256"]:
    raise ValueError("Source changed. Review stroke references before reuse.")
head, cols, *lines = raw.decode().splitlines()
nodes = {n["id"]: n for n in data["nodes"]}


def collect(key, path=()):
    if key in path:
        raise ValueError("Parent cycle")
    ids = set(nodes[key].get("strokes", []))
    for child in nodes.values():
        if child["parent"] == key:
            ids.update(collect(child["id"], (*path, key)))
    if not all(1 <= i <= len(lines) for i in ids):
        raise ValueError("Invalid stroke ID")
    return ids


if __name__ == "__main__":
    ids = collect(sys.argv[1])
    if not ids:
        raise ValueError("No labeled strokes")
    print(head, cols, *(lines[i - 1] for i in sorted(ids)), sep="\n")
