"""Read vectorizer geometry in the common 1024 px crop, retaining source IDs."""

from collections import defaultdict
from pathlib import Path
import re
import numpy as np

here = Path(__file__).resolve().parents[2]
root = here / "build/fusion"
prior = here / "build/prior"
keys = ("8755417", "8659492", "9246148")
gvs = (
    root
    / "virtual_sketching-main/outputs/sampling/clean_line_drawings__pretrain_clean_line_drawings"
)
liu = root / "Bezier_splatting-main"


def virtual(file):
    """Group pen-down quadratic segments. Cursor and window follow the NPZ decoder."""
    d = np.load(file)
    assert d["image_size"] == 1024
    actions = iter(d["strokes_data"])
    for start, count in zip(d["init_cursors"], d["round_length"], strict=True):
        p = start * 1024
        window = 128
        chain = []
        for _ in range(count):
            up, cy, cx, dy, dx, width, scale = next(actions)
            delta = np.array([dx, dy]) * (window / 2)
            q = p + delta
            if not up:
                chain.append([p, p + delta * [cx, cy], q])
            if (up or np.any((q < 0) | (q > 1023))) and chain:
                yield np.array(chain)
                chain = []
            window = np.clip(window * scale, 32, 1024)
            p = q.clip(0, 1023)
        if chain:
            yield np.array(chain)
    assert next(actions, None) is None


def splats(k):
    import torch

    file = next(liu.glob(f"checkpoints/DIV2K/*_15000_*/{k}/gaussian_model.pth.tar"))
    data = torch.load(file, map_location="cpu", weights_only=True)
    # The CUDA kernel uses integer pixel centers. Canvas uses half-integers.
    p = (data["_control_points"].numpy() + 1) * 512 + 0.5
    assert p.shape[1:] == (10, 2)
    chains = p[:, np.arange(4)[None, :] + np.arange(0, 9, 3)[:, None]]
    # Diagnostic only: omit depth/occlusion and the overlap of successive splats.
    opacity = data["_opacity"].sigmoid().numpy()
    gray = data["_features_dc"].clamp(0, 1).numpy().mean(1)
    ink = opacity * (1 - gray[:, None])
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width="1024" height="1024" stroke="black" fill="none">'
    ]
    for i, chain in enumerate(chains):
        for j, curve in enumerate(chain):
            vals = ["%.5f,%.5f" % tuple(row) for row in curve]
            svg.append(
                f'<path id="c{i}-{j}" stroke-opacity="{ink[i, j]:.6f}" d="M{vals[0]}C{" ".join(vals[1:])}"/>'
            )
    (root / k / "weighted.svg").write_text("\n".join(svg + ["</svg>"]))
    print(
        k,
        "white curves",
        sum(gray > 0.95),
        "low ink segments",
        int((ink < 0.05).sum()),
        "of",
        ink.size,
        flush=True,
    )
    return chains


def deep_chains(svg):
    """Walk only degree-two vertices. Never infer a pairing at a junction."""
    adj = defaultdict(set)
    edges = re.findall(r'M ([^ ]+) L ([^ "]+)', svg)
    for i, (a, b) in enumerate(edges):
        adj[a].add(i)
        adj[b].add(i)
    used = set()
    for start in sorted(adj, key=lambda x: len(adj[x]) == 2):
        for edge in sorted(adj[start]):
            if edge in used:
                continue
            seq = [start]
            while True:
                used.add(edge)
                a, b = edges[edge]
                v = b if seq[-1] == a else a
                seq.append(v)
                if len(adj[v]) != 2 or not (adj[v] - used):
                    break
                edge = next(iter(adj[v] - used))
            yield np.array([v.split(",") for v in seq], float) / 2
    assert len(used) == len(edges) > 0


def curves(k):
    for res in (512, 1024):
        s = (prior / f"{k}-poly{res}.svg").read_text()
        for pts in re.findall(r'<polyline points="([^"]+)"', s):
            yield (
                f"Poly{res}",
                np.fromstring(pts.replace(",", " "), sep=" ").reshape(-1, 2)
                * (1024 / res),
            )
    s = (prior / f"rdp/svg_full/{k}_final.svg").read_text()
    for pts in re.findall(r'<path d="M ([^"]+)"', s):
        yield (
            "Deep512",
            np.fromstring(pts.replace(",", " ").replace("L", " "), sep=" ").reshape(
                -1, 2
            ),
        )
    folder = "result" if k == "8659492" else "res" + k
    s = (prior / f"{folder}/svg_full/{k}_refine.svg").read_text()
    for p in deep_chains(s):
        yield "Deep1024", p
    for name, chains in [
        ("GVS", list(virtual(gvs / f"seq_data/{k}_0.npz"))),
        ("Liu", splats(k)),
    ]:
        svg = [
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width="1024" height="1024" stroke="black" fill="none">'
        ]
        t = np.linspace(0, 1, 49)
        for i, chain in enumerate(chains):
            cmd = "C" if len(chain[0]) == 4 else "Q"
            points = np.vstack((chain[0, 0], chain[:, 1:].reshape(-1, 2)))
            values = ["%.5f,%.5f" % tuple(row) for row in points]
            svg.append(
                f'<path id="{name}-{i}" d="M{values[0]}{cmd}{" ".join(values[1:])}"/>'
            )
            # de Casteljau sampling for transfer. Keep the actual controls in SVG.
            q = chain[:, None, :, :]
            while q.shape[2] > 1:
                q = q[:, :, :-1] + np.diff(q, axis=2) * t[None, :, None, None]
            yield name, np.vstack([q[0, 0, 0], q[:, 1:, 0].reshape(-1, 2)])
        (root / k / f"{name}.svg").write_text("\n".join(svg + ["</svg>"]))
