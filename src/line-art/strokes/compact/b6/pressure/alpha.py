"""Convert B6 to B6A and back. Positions and widths in steps of two."""

import re
import string
import sys
from pathlib import Path

alphabet = string.ascii_letters[:50]


def letter(x):
    if not 1 <= x <= 300:
        raise ValueError(x)
    page, r = divmod((x - 1) // 2, 50)
    return ("", "Y", "Z")[page] + alphabet[r]


def encode(w):
    if not re.fullmatch(r"[0-9]+(?:,[0-9]+:[0-9]+)*,[0-9]+|[0-9]+", w):
        raise ValueError("Invalid W")
    code = "".join(letter(int(x)) for x in re.split("[,:]", w))
    decode(code)  # Reject merged positions after rounding.
    return code


def decode(s):
    vals = []
    i = 0
    while i < len(s):
        page = 0
        if s[i] in "YZ":
            page = 1 if s[i] == "Y" else 2
            i += 1
        if i >= len(s):
            raise ValueError("Incomplete escape")
        vals.append(page * 100 + 2 * (alphabet.index(s[i]) + 1))
        i += 1
    if not vals or (len(vals) > 1 and len(vals) % 2):
        raise ValueError("Invalid curve")
    pos = vals[1:-1:2]
    if any(a >= b for a, b in zip([0] + pos, pos + [100])):
        raise ValueError("Invalid positions")
    return ",".join(
        [str(vals[0])]
        + [f"{x}:{y}" for x, y in zip(pos, vals[2:-1:2], strict=True)]
        + list(map(str, vals[1:][-1:]))
    )


def convert(text, reverse=False):
    head, cols, *rows = text.splitlines()
    src, dst = ("!!B6A", "!!B6") if reverse else ("!!B6", "!!B6A")
    if not head.startswith(src + "\t960\t4\t32\t"):
        raise ValueError("Bad version")
    lines = [head.replace(src, dst, 1), cols]
    for row in rows:
        w, og = row.split("\t", 1)
        lines.append((decode(w) if reverse else encode(w)) + "\t" + og)
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    action, src, dst = sys.argv[1:]
    if action not in ("pack", "unpack"):
        raise ValueError("pack or unpack")
    Path(dst).write_text(convert(Path(src).read_text(), action == "unpack"))
