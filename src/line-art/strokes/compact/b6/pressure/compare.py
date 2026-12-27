from optimize import root, output, params, target, cv2, np, field
from experiment import enc, tsv
from width_tokens import pack
from alpha import encode, convert, letter
import csv
import re


def count(s):
    return len(enc.encode_ordinary(s))


def run(path):
    k = path.stem
    ink = target(k)
    results = []
    for folder in [root.parent / "scores", output / "fit"]:
        src = (folder / path.name).read_text()
        hdr, cols, *rows = src.splitlines()
        packed = convert(src)
        even = convert(packed, True)
        assert convert(even) == packed
        if folder.name == "fit":
            (output / "even" / path.name).write_text(even)
            (output / "alpha" / path.name).write_text(packed)
        keep = [hdr, cols]
        for r in rows:
            w, og = r.split("\t", 1)
            t, v = params(w)
            keep.append(field(t, 2 * ((v + 1) // 2)) + "\t" + og)
        for name, data in [
            ("raw", src),
            ("width", "\n".join(keep) + "\n"),
            ("both", even),
        ]:
            ws = [r.split("\t")[0] for r in data.splitlines()[2:]]
            img = tsv.image(data)[:, :, 0]
            if folder.name == "fit" and name != "width":
                cv2.imwrite(
                    str(output / ("even" if name == "both" else "fit") / (k + ".png")),
                    img,
                )
            y = 1 - img.astype(float) / 255
            dice = 2 * np.minimum(ink, y).sum() / (ink.sum() + y.sum())
            nodes = valleys = peaks = tv = 0
            for w in ws:
                t, v = params(w)
                nodes += len(v)
                d = np.diff(v)
                tv += abs(d).sum()
                valleys += ((d[:-1] < 0) & (d[1:] > 0)).sum()
                peaks += ((d[:-1] > 0) & (d[1:] < 0)).sum()

            def code(w):
                if name == "width":
                    return "".join(
                        x.split(":")[0] + letter(int(x.split(":")[1]))
                        if ":" in x
                        else letter(int(x))
                        for x in w.split(",")
                    )
                if name == "raw":
                    return "".join(
                        letter(2 * int(x))
                        if int(x) <= 150
                        else "ZZ" + letter(2 * (int(x) - 150))
                        for x in re.split("[,:]", w)
                    )
                return encode(w)

            results.append(
                [
                    k,
                    folder.name,
                    name,
                    nodes,
                    peaks,
                    valleys,
                    tv / 32,
                    dice,
                    sum(map(count, ws)),
                    sum(count(pack(w)) for w in ws),
                    sum(count(code(w)) for w in ws),
                    count(packed) if name == "both" else count(data),
                ]
            )
    print(k, flush=True)
    return results


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(8) as pool:
        data = list(pool.map(run, sorted((output / "fit").glob("*.brush"))))
    with (output / "results.csv").open("w") as fp:
        writer = csv.writer(fp)
        writer.writerow(
            "id,fit,quantization,nodes,peaks,valleys,variation,dice,W,B6W,letters,total_default".split(
                ","
            )
        )
        for group in data:
            writer.writerows(group)
    for rows in zip(*data):
        nums = np.array([r[3:] for r in rows]).sum(0)
        nums[4] /= len(rows)
        print(rows[0][1:3], nums.tolist())
