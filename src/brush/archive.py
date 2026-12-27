"""Reversible binary storage of a packed Brush document. No external dictionary."""

import zlib
import numpy as np

from brush import SIDE


def pack(text):
    # Each packed stroke becomes a matrix of deltas, one row per field.
    header, *lines = text.splitlines()
    digits = len(str(SIDE * int(header.split()[1])))
    stream = bytearray(header.encode() + b"\n")
    for line in lines:
        if not line.startswith(("W", "V")):
            stream.extend(line.encode() + b"\n")
            continue
        mode, word = line.split()
        sizes = [digits, digits] + ([int(mode[1:])] if mode.startswith("V") else [])
        stride = sum(sizes)
        stream.extend(f"{mode} {len(word) // stride}\n".encode())
        pos = 0
        for size in sizes:
            vals = [int(word[i : i + size]) for i in range(pos, len(word), stride)]
            pos += size
            delta = np.diff(vals, prepend=0)
            for v in delta.tolist():
                u = 2 * v if v >= 0 else -2 * v - 1
                while u >= 128:
                    stream.append(u % 128 + 128)
                    u >>= 7
                stream.append(u)
    return b"BRZ1" + zlib.compress(stream, 9)


def unpack_archive(blob):
    if blob[:4] != b"BRZ1":
        raise ValueError("Expected BRZ1")
    raw = zlib.decompress(blob[4:])
    head, raw = raw.split(b"\n", 1)
    lines = [head.decode()]
    digits = len(str(SIDE * int(head.split()[1])))
    i = 0
    while i < len(raw):
        end = raw.index(b"\n", i)
        line = raw[i:end].decode()
        i = end + 1
        if not line.startswith(("W", "V")):
            lines.append(line)
            continue
        mode, count = line.split()
        sizes = [digits, digits] + ([int(mode[1:])] if mode.startswith("V") else [])
        fields = []
        for size in sizes:
            values = []
            v = 0
            for _ in range(int(count)):
                u = shift = 0
                while True:
                    byte = raw[i]
                    i += 1
                    u |= (byte & 127) << shift
                    if byte < 128:
                        break
                    shift += 7
                v += (u >> 1) ^ -(u & 1)
                values.append(f"{v:0{size}d}")
            fields.append(values)
        lines.append(mode + " " + "".join("".join(p) for p in zip(*fields)))
    return "\n".join(lines) + "\n"
