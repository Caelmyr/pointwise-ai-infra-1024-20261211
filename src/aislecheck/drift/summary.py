from collections import defaultdict
from .contracts import ChannelDelta, Diagnostic


def summary(matches):
    deltas = defaultdict(list)
    for item in matches.pairs:
        deltas[item.rack, item.camera].append(item.delta)
    return {key: summarize(values) for key, values in deltas.items()}


def summarize(inputs):
    count = total = squares = 0
    low = high = None
    for value in inputs:
        count += 1
        total += value
        squares += value*value
        low = value if low is None else min(low, value)
        high = value if high is None else max(high, value)
    return ChannelDelta(count, total, squares, low, high)


def recommend(model, threshold):
    if model.mean() is None:
        return 'gather-model-samples'
    if abs(model.mean()) >= threshold:
        return 'open-recheck'
    return 'monitor'


def combine(model, chart, threshold):
    empty = summarize(())
    for rack, camera in sorted(model.keys() | chart.keys()):
        changed = model.get((rack, camera), empty)
        target = chart.get((rack, camera), empty)
        yield Diagnostic(rack, camera, changed, target, recommend(changed, threshold))