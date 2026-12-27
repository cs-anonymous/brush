"""B4. Space-separated motion pairs. Dots count extra bijective base-26 digits."""

import re
import numpy as np
import b3

HEADER = b3.HEADER.replace("!!B3", "!!B4")


def number(n):
    if not n:
        return "_"
    v = abs(int(n))
    s = ""
    while v:
        v, r = divmod(v - 1, 26)
        s = chr((97 if n > 0 else 65) + r) + s
    return s


def delta(n):
    word = number(n)
    return "." * (len(word) - 1) + word


def read(token, i):
    j = i
    while j < len(token) and token[j] == ".":
        j += 1
    end = j + (j - i) + 1
    word = token[j:end]
    if end > len(token):
        raise ValueError("Incomplete carry")
    if word == "_":
        return 0, end
    if not re.fullmatch("[a-z]+|[A-Z]+", word):
        raise ValueError("Invalid sign or digit")
    n = 0
    for c in word.lower():
        n = 26 * n + ord(c) - 96
    return n if word.islower() else -n, end


def pair(token):
    x, i = read(token, 0)
    y, i = read(token, i)
    if i != len(token) or (x == 0 and y == 0):
        raise ValueError("Invalid movement")
    return x, y


def anchors(g):
    start, *moves = g.split()
    if not re.fullmatch(r"-?\d+,-?\d+", start):
        raise ValueError("Invalid origin")
    return np.cumsum([tuple(map(int, start.split(","))), *map(pair, moves)], axis=0) / 4


def geometry(a):
    return " ".join(
        [f"{a[0, 0]},{a[0, 1]}", *(delta(x) + delta(y) for x, y in np.diff(a, axis=0))]
    )


def decode(text):
    if not text.startswith(HEADER):
        raise ValueError("Expected B4 header")
    lines = text[len(HEADER) :].splitlines()
    if not lines:
        raise ValueError("Empty score")
    for line in lines:
        w, g = line.split("\t")
        yield b3.stroke(w, anchors(g))
