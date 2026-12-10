from collections import defaultdict
from ..instrument.contracts import Channel
from .contracts import Matches, Pair, Unmatched


def scan(readings, channel):
    bins = defaultdict(lambda: {'before': [], 'after': []})
    for item in readings:
        if item.channel == channel:
            bins[item.rack, item.camera, item.sequence][item.phase].append(item)
    return bins


def pair(readings, channel=Channel.MODEL):
    paired = []
    gaps = []
    local = scan(readings, channel)
    for address, phases in sorted(local.items()):
        before, after = phases['before'], phases['after']
        if len(before) == 1 and len(after) == 1:
            paired.append(Pair(*address, before[0], after[0]))
        else:
            issue = 'unobserved-phase' if not before or not after else 'sequence-collision'
            raw = tuple(sorted(item.capture_id for item in (*before, *after)))
            gaps.append(Unmatched(*address, issue, raw))
    return Matches(tuple(paired), tuple(gaps))


def affected_mounts(matches):
    result = {}
    for pair in matches.pairs:
        if pair.earlier.mount != pair.later.mount:
            key = pair.rack, pair.camera, pair.earlier.mount, pair.later.mount
            result.setdefault(key, []).append(pair.sequence)
    return result