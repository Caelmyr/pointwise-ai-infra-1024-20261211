from hashlib import sha256
import json
from pathlib import Path

from .contracts import TimedReading
from .table import parse


def load(path):
    with Path(path).open(encoding='utf-8') as source:
        return parse(json.load(source))


def digest(clocks):
    material = json.dumps(clocks.document(), separators=(',', ':'), sort_keys=True)
    return sha256(material.encode('utf-8')).hexdigest()


def align(clocks, reading):
    tag = reading.clock, reading.epoch
    anchor = clocks.anchors.get(tag)
    if anchor is None:
        raise ValueError(f'no calibration for {reading.clock}/{reading.epoch}')
    return TimedReading(reading, anchor.project(reading.tick), clocks.name)


def audit(clocks, readings):
    normalized = []
    unmatched = []
    for row in readings:
        try:
            normalized.append(align(clocks, row))
        except ValueError as failure:
            unmatched.append({'capture': list(row.capture_id), 'reason': str(failure)})
    normalized.sort(key=lambda item: (item.unified_time, item.reading.capture_id))
    return {
        'clock_map': clocks.name,
        'digest': digest(clocks),
        'normalized': [item.document() for item in normalized],
        'unavailable': unmatched,
    }


def differences(first, second):
    all_addresses = sorted(first.anchors.keys() | second.anchors.keys())
    return [
        {'clock': clock, 'epoch': epoch}
        for clock, epoch in all_addresses
        if first.anchors.get((clock, epoch)) != second.anchors.get((clock, epoch))
    ]


def shared_interval(clocks, selected):
    if not selected:
        raise ValueError('select at least one clock epoch')
    starts = []
    ends = []
    for address in selected:
        anchor = clocks.anchors.get(address)
        if anchor is None:
            raise ValueError(f'unknown clock epoch {address}')
        starts.append(anchor.project(anchor.minimum_tick))
        ends.append(anchor.project(anchor.maximum_tick))
    first = max(starts)
    last = min(ends)
    return {
        'start': first if first <= last else None,
        'end': last if first <= last else None,
        'overlap': first <= last,
    }


def coverage(clocks, observations):
    matched = {}
    for item in observations:
        key = item.clock, item.epoch
        row = matched.setdefault(key, {'inside': 0, 'outside': 0, 'unmapped': 0})
        anchor = clocks.anchors.get(key)
        if anchor is None:
            row['unmapped'] += 1
        elif anchor.minimum_tick <= item.tick <= anchor.maximum_tick:
            row['inside'] += 1
        else:
            row['outside'] += 1
    return [{'clock': clock, 'epoch': epoch, **counts} for (clock, epoch), counts in sorted(matched.items())]


def times_on_clock(clocks, clock):
    return [row.document() for (name, _), row in sorted(clocks.anchors.items()) if name == clock]


def region_for(clocks, clock, epoch):
    entry = clocks.anchors.get((clock, epoch))
    return None if entry is None else entry.document()
