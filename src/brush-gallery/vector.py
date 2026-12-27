"""VMV intersection matching. Use fork before loading torch models in workers."""

from collect import out
from pathlib import Path
import sys
import os

for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[name] = "1"
import json  # noqa: E402
import traceback  # noqa: E402
import time  # noqa: E402
import multiprocessing  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

strokes = Path(__file__).resolve().parents[1] / "line-art/strokes"
sys.path.insert(0, str(strokes))
import predict as vm  # noqa: E402

vm.torch.set_num_threads(1)


def init(lock):
    global gpu
    gpu = lock
    global c, j
    c = vm.model("centerline", "ResNextUNetLarge")
    j = vm.model("intersection", "SceneGraphVectorModel", 1000, 32)


def run(f):
    d = f.parent
    try:
        start = time.time()
        x = vm.imgpreprocess.preprocess(
            Image.open(f).convert("L"), invert=True, skip_norm=True
        )
        pred = vm.centerline.predict_centerline(c, x)
        Image.fromarray(255 - np.array(pred)).save(d / "center.png")
        mirror = False
        try:
            graph, ok = vm.process(np.array(pred))
        except (ValueError, KeyError) as err:
            if isinstance(err, ValueError) and "unpack" not in str(err):
                raise
            mirror = True
            graph, ok = vm.process(np.array(pred)[:, ::-1].copy())
        lines, conn = vm.compute_polylines(graph)
        print(
            "segments",
            d.name,
            len(lines),
            ok,
            round(time.time() - start, 1),
            flush=True,
        )
        dr, seg, R, edges, _ = vm.intersections.build_intersection_segmentation(
            lines, conn, 1024, 1024
        )
        j.max_objects = len(edges) + 1
        if os.environ.get("BRUSH_GPU"):
            batch = vm.intersections.prepare_batch(dr, seg, R, edges)
            with gpu, vm.torch.no_grad():
                try:
                    mat = (
                        j.cuda()({k: v.cuda() for k, v in batch.items()})[0]
                        .cpu()
                        .numpy()
                    )
                except vm.torch.cuda.OutOfMemoryError:
                    mat = None
                finally:
                    j.cpu()
                    vm.torch.cuda.empty_cache()
            if mat is None:
                mat = vm.intersections.predict(j, dr, seg, R, edges)
        else:
            mat = vm.intersections.predict(j, dr, seg, R, edges)
        paths = vm.intersections.get_matched_lines(mat, edges)
        polys = [np.concatenate(p) for p in paths]
        if mirror:
            for points in polys:
                points[:, 0] = 1024 - points[:, 0]
        obj = dict(
            size=1024,
            segments=len(lines),
            mirror=mirror,
            paths=[p.tolist() for p in polys],
        )
        (d / "paths.tmp").write_text(json.dumps(obj, separators=(",", ":")))
        (d / "paths.tmp").replace(d / "paths.json")
        print("matched", d.name, len(paths), round(time.time() - start, 1), flush=True)
    except Exception:
        print("error", f, traceback.format_exc(), flush=True)


if __name__ == "__main__":
    files = [
        f
        for f in sorted(out.glob("*/line.png"))
        if not (f.parent / "paths.json").exists()
    ]
    ctx = multiprocessing.get_context("fork")
    if sys.argv[1:]:
        files = [
            out / k / "line.png"
            for k in sys.argv[1:]
            if not (out / k / "paths.json").exists()
        ]
    with ctx.Pool(
        int(os.environ.get("BRUSH_WORKERS", 12)), init, (ctx.Lock(),)
    ) as pool:
        list(pool.imap_unordered(run, files))
