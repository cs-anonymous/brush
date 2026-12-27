"""Run Gerstner et al.'s two models and keep matched polylines before plotting."""

from pathlib import Path
import sys
import importlib.util
import json
import torch
import numpy as np
from PIL import Image

here = Path(__file__).resolve().parent
root = here.parents[1] / "build/strokes"
if here.parents[1].name == "src":
    root = here.parents[2] / "build/strokes"
repo = root / "InvolutionStrokeVectorization-main"
sys.path[:0] = [str(root / "deps"), str(repo / "main")]
import centerline  # noqa: E402
import intersections  # noqa: E402
import imgpreprocess  # noqa: E402
from graph_extraction.build_linegraph import process, compute_polylines  # noqa: E402


# Avoid copying the entire position dictionary for every local read.
from graph_extraction import graph_clusters  # noqa: E402
import networkx as nx  # noqa: E402


class Positions:
    def __init__(self, g):
        self.g = g

    def __getitem__(self, i):
        return self.g.nodes[i]["pos"]


class LocalGraph:
    def __getattr__(self, key):
        return getattr(nx, key)

    def get_node_attributes(self, g, key):
        if key == "pos" and sys._getframe(1).f_code.co_name in {
            "graph_outer_face",
            "edge_vector",
            "get_outbound_vector",
            "optimal_cluster_search",
        }:
            return Positions(g)
        return nx.get_node_attributes(g, key)


graph_clusters.nx = LocalGraph()


def model(name, cls, *args):
    spec = importlib.util.spec_from_file_location(
        name, repo / (name + "_model") / "mymodel.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    net = getattr(module, cls)(*args)
    state = torch.load(
        repo / "main" / (name + "_checkpoint.pt"), weights_only=True, map_location="cpu"
    )["state_dict"]
    net.load_state_dict({k.removeprefix("model."): v for k, v in state.items()})
    return net.eval()


if __name__ == "__main__":
    torch.set_num_threads(6)
    c = model("centerline", "ResNextUNetLarge")
    j = model("intersection", "SceneGraphVectorModel", 1000, 32)
    for k in sys.argv[1:]:
        # The stored grayscale input is sufficient even outside the repository.
        path = here / f"{k}-input.png"
        if path.exists():
            img = Image.open(path).convert("L")
        else:
            original = Image.open(here.parent / "results" / f"{k}.png")
            left = 2048 if k in ("yae", "9344357", "photo") else 0
            img = original.crop((left, 0, left + 1024, 1024)).convert("L")
            img.save(path)
        assert img.size == (1024, 1024)
        print("starting", k, flush=True)

        x = imgpreprocess.preprocess(img, invert=True, skip_norm=True)
        pred = centerline.predict_centerline(c, x)
        pred.save(root / f"{k}-center.png")
        graph, success = process(np.array(pred))
        lines, conn = compute_polylines(graph)
        print("segments", len(lines), success, flush=True)
        dr, seg, R, edges, _ = intersections.build_intersection_segmentation(
            lines, conn, 1024, 1024
        )
        # The public inference code supplies unpadded batches, unlike training.
        j.max_objects = len(edges) + 1
        mat = intersections.predict(j, dr, seg, R, edges)
        paths = intersections.get_matched_lines(mat, edges)
        print("matched", len(paths), flush=True)
        (here / f"{k}.json").write_text(
            json.dumps(
                dict(
                    size=1024,
                    segments=len(lines),
                    paths=[np.concatenate(p).tolist() for p in paths],
                ),
                separators=(",", ":"),
            )
        )
