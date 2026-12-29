"""Generate B6A for JKL line art without changing the original Fine gallery."""

import multiprocessing as mp
import os
import shutil
import sys

import vector
from clean_input import faces, out

dest = out.parent / "brush-light"


def process(key):
    from clean_vector import process as match
    from clean import variants

    folder = dest / key
    folder.mkdir(exist_ok=True, parents=True)
    source = out.parent / "extract" / key / "jkl.png"
    target = folder / "line.png"
    if target.exists() and target.read_bytes() != source.read_bytes():
        raise ValueError(f"Input changed, use a fresh cache for {key}")
    shutil.copyfile(source, target)
    match(target)
    code = (folder / "final.brush").read_text()
    _, filtered, _ = variants(key, code, True)
    (folder / "V4.brush").write_text(filtered)
    shutil.copyfile(target, folder / "clean.png")


if __name__ == "__main__":
    ctx = mp.get_context("fork")
    with ctx.Pool(
        int(os.getenv("BRUSH_WORKERS", "8")), vector.init, (ctx.Lock(),)
    ) as pool:
        list(pool.imap_unordered(process, sys.argv[1:] or faces))
