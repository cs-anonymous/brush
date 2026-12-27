"""Optional D records for measured pen input, indexed separately from fitted ink."""

import numpy as np

# milliseconds from first pen down, micrometers, percent, hundredths of a radian
SCALE = np.array([1000, 1e6, 1e6, 100, 100, 100])
TOL = np.array([2, 70, 70, 2, 1, 1])
CHANNELS = ["TIMESTAMP", "X", "Y", "PRESSURE", "ALTITUDE", "AZIMUTH"]


def measurements(model):
    names = {
        c.id: c.type.name
        for sc in model.input_configuration.sensor_contexts
        for group in sc.sensor_channels_contexts
        for c in group.channels
    }
    data = []
    for stroke in model.strokes:
        sd = model.sensor_data.sensor_data_by_id(stroke.sensor_data_id)
        fields = {names[ch.id]: ch.values for ch in sd.data_channels}
        data.append(np.column_stack([fields[name] for name in CHANNELS]))
    origin = min(s[0, 0] for s in data)
    for s in data:
        s[:, 0] -= origin
    return data


def compress(samples):
    q = np.rint(samples * SCALE).astype(np.int64)
    keep = {0, len(q) - 1}
    todo = [(0, len(q) - 1)]
    while todo:
        i, j = todo.pop()
        if j - i < 2:
            continue
        prediction = np.linspace(q[i], q[j], j - i + 1)
        error = (np.abs(q[i : j + 1] - prediction) / TOL).max(axis=1)
        if error.max() > 1:
            k = i + error.argmax()
            keep.add(k)
            todo.extend([(i, k), (k, j)])
    return "D " + " ".join(",".join(map(str, [n, *q[n]])) for n in sorted(keep))


def restore(line):
    values = np.array([list(map(int, word.split(","))) for word in line.split()[1:]])
    index = values[:, 0]
    return (
        np.column_stack(
            [np.interp(np.arange(index[-1] + 1), index, v) for v in values[:, 1:].T]
        )
        / SCALE
    )


def add_dynamics(model, text):
    samples = measurements(model)
    output = []
    remaining = iter(samples)
    for line in text.splitlines():
        output.append(line)
        if line.startswith(("W", "V")):
            output.append(compress(next(remaining)))
    result = "\n".join(output) + "\n"
    decoded = [restore(line) for line in result.splitlines() if line.startswith("D ")]
    assert len(samples) == len(decoded)
    error = np.abs(np.vstack(decoded) - np.vstack(samples))
    assert np.all(error.max(axis=0) * SCALE <= TOL + 0.501)
    return result, len(error), error
