"""Non-generative control, and a local colour correction of Marigold lighting."""

import sys
from compare import examples, save, np, cv2


def smooth(a):
    return cv2.pyrMeanShiftFiltering(a, sp=8, sr=22, maxLevel=1)


def correct(base, clean):
    # Recover saturated detail where albedo has collapsed to nearly black.
    hsv = cv2.cvtColor(clean, cv2.COLOR_RGB2HSV).astype("float32")
    dark = np.clip((110.0 - base.max(2)) / 55, 0, 1)
    color = np.clip((hsv[:, :, 1] - 42) / 55, 0, 1) * np.clip(
        (hsv[:, :, 2] - 70) / 65, 0, 1
    )
    mask = cv2.GaussianBlur(color * dark, (5, 5), 1)[:, :, None]
    return smooth(np.rint(base * (1 - mask) + clean * mask).astype("uint8"))


if __name__ == "__main__":
    for key, d, rgb in examples(sys.argv[1:]):
        line = cv2.imread(str(d / "jkl.png"), 0)
        mask = cv2.dilate((line < 184).astype("uint8"), np.ones((3, 3), "uint8"))
        clean = cv2.inpaint(np.asarray(rgb), mask, 3, cv2.INPAINT_TELEA)
        save(d, "meanshift", smooth(clean))
        base = cv2.imread(str(d / "iid.png"))[:, :, ::-1]
        save(d, "corrected", correct(base, clean))
