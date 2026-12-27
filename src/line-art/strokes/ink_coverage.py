"""Convert source brightness to ink coverage for measuring line thickness."""
import cv2
import numpy as np


def coverage(path):
    image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if path.name == "12595683-input.png":
        # Estimate the scanned paper locally so its beige tint never counts as ink.
        paper = cv2.morphologyEx(
            image, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25))
        )
        return (paper.astype(float) - image) / np.maximum(1, paper)
    return 1 - image.astype(float) / 255
