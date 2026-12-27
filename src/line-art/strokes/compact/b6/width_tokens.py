"""Lossless B6 width packing. Only the benchmark needs tiktoken."""

import csv
import re
import sys
from collections import Counter
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED


def pack(w):
    if (
        not re.fullmatch(
            r"[1-9][0-9]{0,2}(?:,[1-9][0-9]?:[1-9][0-9]{0,2})*(?:,[1-9][0-9]{0,2})?", w
        )
        or ":" in w.split(",")[-1]
    ):
        raise ValueError("Expected canonical B6 widths from 1 to 999")
    return "".join("00" + x if len(x) == 3 else x.zfill(2) for x in re.split("[,:]", w))


def unpack(s):
    if not re.fullmatch("[0-9]+", s):
        raise ValueError("Expected decimal digits")
    values = []
    i = 0
    while i < len(s):
        size = 5 if s[i : i + 2] == "00" else 2
        if i + size > len(s):
            raise ValueError("Incomplete width field")
        values.append(str(int(s[i : i + size])))
        i += size
    if len(values) > 1 and len(values) % 2:
        raise ValueError("Incomplete position/width pair")
    out = (
        values[:1]
        + [a + ":" + b for a, b in zip(values[1:-1:2], values[2:-1:2], strict=True)]
        + values[1:][-1:]
    )
    w = ",".join(out)
    if pack(w) != s:
        raise ValueError("Noncanonical width")
    return w


def convert(text, reverse=False):
    src, dst = ("!!B6W", "!!B6") if reverse else ("!!B6", "!!B6W")
    header, cols, *rows = text.splitlines(keepends=True)
    if not header.startswith(src + "\t") or cols.rstrip() != "**W\t**O\t**G":
        raise ValueError("Wrong source format")
    result = [header.replace(src, dst, 1), cols]
    for line in rows:
        w, rest = line.split("\t", 1)
        result.append((unpack(w) if reverse else pack(w)) + "\t" + rest)
    return "".join(result)


def benchmark():
    import tiktoken

    enc = tiktoken.get_encoding("o200k_base")
    root = Path(__file__).resolve().parent
    total = Counter()
    with (
        ZipFile(root / "widths.zip", "w", ZIP_DEFLATED) as archive,
        (root / "width_tokens.csv").open("w") as fp,
    ):
        archive.write(__file__, "width_tokens.py")
        table = csv.writer(fp)
        for path in sorted((root / "scores").glob("*.brush")):
            text = path.read_bytes().decode()
            alt = convert(text)
            assert convert(alt, True).encode() == path.read_bytes()
            archive.writestr(path.stem + ".b6w", alt)
            header, cols, *rows = text.splitlines(keepends=True)
            c = Counter()
            c["W"] = c["O"] = c["G"] = c["overhead"] = 0
            c["overhead"] = len(enc.encode(header + cols))
            for row in rows:
                w, o, g = row.rstrip("\n").split("\t")
                c["W"] += len(enc.encode(w))
                c["O"] += len(enc.encode(o))
                c["punctuation_in_W"] += w.count(",") + w.count(":")
                c["packed_W"] += len(enc.encode(pack(w)))
                c["comma_W"] += len(
                    enc.encode(
                        ",".join(
                            pack(x.split(":")[0]) + pack(x.split(":")[1])
                            if ":" in x
                            else x
                            for x in w.split(",")
                        )
                    )
                )
                for token in enc.decode_tokens_bytes(enc.encode("\t" + g + "\n")):
                    c["G" if token.strip() else "overhead"] += 1
                c["overhead"] += 1
            c["total"] = len(enc.encode(text))
            c["packed_total"] = len(enc.encode(alt))
            assert sum(c[k] for k in ("W", "O", "G", "overhead")) == c["total"]
            assert c["packed_total"] == c["total"] - c["W"] + c["packed_W"] + len(
                enc.encode("!!B6W\t")
            ) - len(enc.encode("!!B6\t"))
            if not total:
                table.writerow(["file", *c])
            table.writerow([path.stem, *c.values()])
            total.update(c)
        table.writerow(["ALL", *total.values()])
    print(total)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        benchmark()
    else:
        action, src, dst = sys.argv[1:]
        if action not in ("pack", "unpack"):
            raise ValueError("Use pack or unpack")
        Path(dst).write_bytes(
            convert(Path(src).read_bytes().decode(), action == "unpack").encode()
        )
