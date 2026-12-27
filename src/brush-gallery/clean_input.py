"""Pilot regions in a 320-square preview. Keep V0 and use separate VMV caches."""

from collect import out
import cv2
import numpy as np
from PIL import Image, ImageOps

root = out.parent / "brush-clean"
faces = {
    "5923957": (164, 86, 213, 130),
    "5772441": (79, 54, 153, 120),
    "8659492": (92, 125, 238, 235),
    "9246148": (109, 73, 189, 130),
    "6863366": (134, 104, 265, 217),
    "5501779": (85, 54, 200, 176),
    "6804699": (93, 49, 171, 123),
    "4768727": (186, 106, 226, 142),
}


# Additional boxes measured on 300 px square contact sheets.
extra = {
    "4651575": [(95, 35, 197, 144), (109, 154, 214, 249)],
    "5493769": [(122, 45, 166, 95)],
    "7692788": [(104, 77, 194, 151)],
    "7909717": [(123, 75, 197, 139)],
    "8993413": [(126, 61, 202, 116)],
    "7824189": [(130, 36, 185, 84)],
    "8645358": [(115, 33, 153, 68)],
    "8755417": [(112, 89, 211, 172)],
    "10653599": [(139, 80, 226, 163), (60, 172, 106, 216)],
    "10944593": [(118, 82, 173, 133)],
    "5439510": [(137, 55, 186, 103)],
    "6337974": [(100, 104, 202, 185)],
    "7666103": [(94, 76, 188, 153)],
    "5459037": [(108, 74, 171, 134)],
    "6231167": [(149, 149, 209, 192)],
    "10278620": [(97, 47, 140, 89)],
    "9885463": [(119, 86, 189, 147)],
    "5015887": [(160, 41, 207, 85)],
    "7529257": [(66, 62, 101, 95), (66, 179, 98, 204), (182, 70, 230, 112)],
    "5231061": [(154, 43, 185, 74)],
    "6262764": [(52, 110, 123, 164), (212, 108, 267, 155)],
    "5567302": [(130, 61, 177, 101)],
    "4227055": [
        (186, 87, 223, 126),
        (123, 133, 154, 168),
        (255, 143, 289, 181),
        (100, 195, 131, 226),
    ],
    "7405291": [
        (61, 23, 114, 64),
        (72, 101, 120, 146),
        (75, 253, 119, 290),
        (165, 12, 221, 66),
        (165, 87, 221, 147),
        (165, 164, 221, 213),
        (165, 227, 221, 289),
    ],
}
faces = {k: [box] for k, box in faces.items()}
faces.update({k: np.array(boxes) * 320 / 300 for k, boxes in extra.items()})
if len(faces) != 32:
    raise ValueError("Expected the fixed 32-image panel")


def region(k, x, y, size):
    if k is None:
        return np.zeros(np.broadcast(x, y).shape, dtype=bool)
    result = False
    for left, t, r, b in np.asarray(faces[k]) * size / 320:
        result = result | ((left <= x) & (x <= r) & (t <= y) & (y <= b))
    return result


def prepare(k):
    prepare_folder(out / k, root / k, k)


def prepare_folder(d, target, k=None):
    im = Image.open(next(d.glob("original.*"))).convert("RGBA")
    rgb = Image.new("RGB", im.size, "white")
    rgb.paste(im, mask=im.getchannel("A"))
    rgb = ImageOps.pad(
        rgb, (1024, 1024), color="white", method=Image.Resampling.LANCZOS
    )
    ink = 1 - cv2.imread(str(d / "line.png"), 0).astype("f") / 255
    # A thick field of ink survives morphological opening.
    avg = cv2.blur(ink, (11, 11))
    dense = cv2.morphologyEx(
        (avg > 0.225).astype("f"),
        cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 19)),
    )
    density = cv2.GaussianBlur(dense, (0, 0), 2)
    # Preserve colour boundaries at a coarser scale than most screen tones.
    low = cv2.GaussianBlur(np.asarray(rgb).astype("f"), (0, 0), 2.5)
    edge = (
        cv2.dilate(low, np.ones((7, 7), "u1")) - cv2.erode(low, np.ones((7, 7), "u1"))
    ).max(2)
    guard = np.clip((edge - 18) / 55, 0, 1)
    peak = cv2.dilate(ink, np.ones((5, 5), "u1"))
    weak = np.clip((0.36 - peak) / 0.25, 0, 1)
    factor = (1 - 0.98 * density * (1 - guard)) * (1 - 0.88 * weak * (1 - guard))
    y, x = np.ogrid[:1024, :1024]
    factor[region(k, x, y, 1024)] = 1
    target.mkdir(parents=True, exist_ok=True)
    raster = np.round(255 * (1 - ink * factor)).astype("u1")
    line = target / "line.png"
    if line.exists() and not np.array_equal(np.asarray(Image.open(line)), raster):
        raise RuntimeError(f"Archive {target} before replacing its VMV inputs")
    Image.fromarray(raster).save(line)


if __name__ == "__main__":
    for k in faces:
        prepare(k)
