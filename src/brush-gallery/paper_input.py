"""Recover the embedded RGBA layers in Fig. 7, Ours, arXiv:2603.14925v2."""

from pathlib import Path
import sys
import fitz
from PIL import Image, ImageOps
import numpy as np


def extract(pdf, folder):
    page = pdf[7]
    assert "Figure 7." in page.get_text()
    folder.mkdir(exist_ok=True, parents=True)
    table = {x: (sm, w, h) for x, sm, w, h, *_ in page.get_images()}
    for name, x in dict(
        input=754, lineart=727, flat=756, shadow=728, highlight=726, recomposition=729
    ).items():
        sm, w, h = table[x]
        assert (w, h) == (768, 1152)
        # MuPDF handles the black /Matte on these JPEGs. The decoded
        # buffer can include a fourth channel even for /DeviceRGB.
        pix = fitz.Pixmap(pdf, x)
        if pix.alpha:
            pix = fitz.Pixmap(pix, 0)
        assert pix.n == 3 and pix.stride == 3 * w
        rgb = Image.frombytes("RGB", (w, h), pix.samples)
        if sm:
            rgb.putalpha(Image.frombytes("L", (w, h), fitz.Pixmap(pdf, sm).samples))
        rgb.save(folder / (name + ".png"))


def trace(folder):
    import multiprocessing as mp
    import vector
    from clean_vector import process

    p = Image.open(folder / "lineart.png").convert("RGBA")
    im = ImageOps.pad(
        Image.fromarray(255 - np.asarray(p.getchannel("A"))), (1024, 1024), color=255
    )
    im.save(folder / "line.png")
    vector.init(mp.Lock())
    process(folder / "line.png")


if __name__ == "__main__":
    folder = Path(sys.argv[2])
    if sys.argv[1] != "--layers":
        extract(fitz.open(sys.argv[1]), folder)
    trace(folder)
