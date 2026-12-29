"""Compare cleaning before/after the initial geometric join on paired inputs."""

from concurrent.futures import ProcessPoolExecutor
import cv2
import networkx as nx
import numpy as np
from brush_budget import load
from brush_gauss import compile_kernel, keys, out, save
from brush_structure import candidates, directions, run, select_links

directory = out / "ordering"


def match(parts):
    """Maximize total continuation evidence, leaving weak ends unmatched."""
    choices = candidates(parts)
    graph = nx.Graph()
    for cost, u, v, _, _ in choices:
        graph.add_edge(u, v, weight=round((4.25 - cost) * 10000))
    pairs = {tuple(sorted(edge)) for edge in nx.max_weight_matching(graph)}
    # Keep the same ban on cycles as in the previous greedy baseline.
    return select_links(parts, [item for item in choices if item[1:3] in pairs])


def pocket_guard(ref):
    """Keep short arcs following a small bounded paper component on one side."""
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    ink = cv2.morphologyEx((1 - ref > 0.35).astype("uint8"), cv2.MORPH_CLOSE, kernel)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(1 - ink, connectivity=8)
    height, width = ref.shape
    x, y, w, h, area = stats.T
    valid = (
        (area >= 60)
        & (area <= 900)
        & (np.minimum(w, h) >= 6)
        & (x > 0)
        & (y > 0)
        & (x + w < width)
        & (y + h < height)
    )
    valid[0] = False
    labels = np.where(valid[labels], labels, 0)

    def protect(p):
        q = p.xy
        if cv2.contourArea(q.astype("f")) < 0.025 * (len(q) - 1) ** 2:
            return False
        normal = directions(q)[:, ::-1] * [1, -1]
        for offset in (3, -3, 5, -5):
            u, v = (
                np.floor(q + offset * normal)
                .astype(int)
                .clip(0, [width - 1, height - 1])
                .T
            )
            votes = np.bincount(labels[v, u], minlength=2)
            if votes[1:].max() >= 0.55 * len(q):
                return True
        return False

    return protect


def compare(k):
    f = load(k, "direct")
    f.polish(0.32, 1)
    save(k, "unjoined", f)
    for source in ("unjoined", "direct", "joined"):
        run(k, source, source=source, output=directory)

    guard = pocket_guard(load(k, "direct").ref)
    for tag, source in [("protected", "unjoined"), ("both", "full")]:
        run(k, tag, source=source, output=directory, protect=guard)
    run(k, "deferred", source="unjoined", output=directory, protect=guard, defer=True)
    run(
        k, "matching", source="unjoined", output=directory, protect=guard, matcher=match
    )


if __name__ == "__main__":
    compile_kernel()
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(compare, keys))
