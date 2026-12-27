"""Run the unchanged VMV and B6A on pilot inputs."""

import os
import vector
from clean_input import root, faces
import multiprocessing as mp


def process(f):
    if not (f.parent / "paths.json").exists():
        vector.run(f)
        if not (f.parent / "paths.json").exists():
            raise RuntimeError(f)
    if not (f.parent / "metrics.json").exists():
        import compress

        compress.run(f.parent / "paths.json")
        if not (f.parent / "metrics.json").exists():
            raise RuntimeError(f)


if __name__ == "__main__":
    ctx = mp.get_context("fork")
    with ctx.Pool(
        int(os.getenv("BRUSH_WORKERS", "8")), vector.init, (ctx.Lock(),)
    ) as pool:
        list(pool.imap_unordered(process, [root / k / "line.png" for k in faces]))
