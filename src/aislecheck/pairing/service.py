from ..instrument.contracts import Channel
from ..instrument.service import symbol
from .pairs import affected_mounts, pair


def scan_rack(survey, rack, channel='model'):
    name = symbol(rack, 'rack')
    data = survey.rack(name)
    if not data:
        raise ValueError('no readings for rack')
    return pair(data, Channel(channel))


def issues(matches):
    rack_moves = affected_mounts(matches)
    return {
        'moves': [
            {'rack': rack, 'camera': camera, 'from': origin, 'to': current, 'sequences': ids}
            for (rack, camera, origin, current), ids in sorted(rack_moves.items())
        ],
        'unobserved': sum(item.reason == 'unobserved-phase' for item in matches.unmatched),
        'ambiguous': sum(item.reason == 'sequence-collision' for item in matches.unmatched),
    }


def all_racks(survey, channel):
    return {
        rack: scan_rack(survey, rack, channel).record()
        for rack in survey.groups()
    }


def matched_epochs(matches):
    counts = {}
    for pair in matches.pairs:
        key = pair.earlier.epoch, pair.later.epoch
        counts[key] = counts.get(key, 0) + 1
    return [{'before': left, 'after': right, 'pairs': count} for (left, right), count in sorted(counts.items())]


def split_cameras(matches):
    assigned = {}
    for item in matches.pairs:
        report = assigned.setdefault(item.camera, {'paired': [], 'unpaired': []})
        report['paired'].append(item.sequence)
    for issue in matches.unmatched:
        report = assigned.setdefault(issue.camera, {'paired': [], 'unpaired': []})
        report['unpaired'].append(issue.sequence)
    return {
        name: {section: sorted(values) for section, values in row.items()}
        for name, row in sorted(assigned.items())
    }


def measure_lag(matches):
    time_differences = {}
    for item in matches.pairs:
        if (item.earlier.clock, item.earlier.epoch) == (item.later.clock, item.later.epoch):
            time_differences[item.rack, item.camera, item.sequence] = item.later.tick - item.earlier.tick
    return [
        {'rack': rack, 'camera': camera, 'sequence': ident, 'raw_tick_delta': gap}
        for (rack, camera, ident), gap in sorted(time_differences.items())
    ]


def eligibility(matches, mount):
    symbol(mount, 'mount')
    compatible = []
    for pair in matches.pairs:
        if pair.earlier.mount == mount and pair.later.mount == mount:
            compatible.append({'camera': pair.camera, 'sequence': pair.sequence})
    return {'mount': mount, 'physical_repeats': compatible}


def select_pair(matches, camera, sequence):
    for item in matches.pairs:
        if item.camera == camera and item.sequence == sequence:
            return item.record()
    raise ValueError('pair not available')
