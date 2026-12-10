from collections import Counter
from pathlib import Path

from .contracts import Channel, Survey
from .decode import decode, records, symbol, checked_int


def collect(input_rows):
    unique = {}
    repeats = 0
    for row in input_rows:
        prior = unique.get(row.capture_id)
        if prior is not None:
            if prior != row:
                raise ValueError(f'capture payload changed at {row.capture_id}')
            repeats += 1
        else:
            unique[row.capture_id] = row
    return Survey(tuple(unique[key] for key in sorted(unique)), repeats)


def read(path):
    with Path(path).open(encoding='utf-8') as source:
        return collect(records(source))


def inspect(survey):
    bins = Counter(row.diagnostic_address for row in survey.readings)
    return {
        'racks': list(survey.groups()),
        'readings': len(survey.readings),
        'redelivered': survey.repeat_count,
        'groups': [
            {'rack': rack, 'camera': camera, 'mount': mount, 'phase': phase, 'channel': channel, 'count': count}
            for (rack, camera, mount, phase, channel), count in sorted(bins.items())
        ],
    }


def reviews(survey, rack, phase):
    return tuple(item for item in survey.rack(rack) if item.phase == phase and item.channel == Channel.CHART)


def select(survey, *, rack=None, camera=None, mount=None):
    criteria = {'rack': rack, 'camera': camera, 'mount': mount}
    fields = {name: symbol(value, name) for name, value in criteria.items() if value is not None}
    return collect(row for row in survey.readings if all(getattr(row, key) == value for key, value in fields.items()))


def source_history(survey):
    captures = {}
    for item in survey.readings:
        key = item.source, item.clock
        prior = captures.setdefault(key, {'epochs': set(), 'models': set(), 'positions': set(), 'count': 0})
        prior['epochs'].add(item.epoch)
        prior['models'].add(item.channel.value)
        prior['positions'].add(item.mount)
        prior['count'] += 1
    return [
        {'source': source, 'clock': clock, 'epochs': sorted(item['epochs']), 'positions': sorted(item['positions']),
         'channels': sorted(item['models']), 'captures': item['count']}
        for (source, clock), item in sorted(captures.items())
    ]


def export(path, survey):
    import json

    target = Path(path)
    with target.open('x', encoding='utf-8') as destination:
        for row in survey.readings:
            destination.write(json.dumps(row.document(), sort_keys=True) + '\n')
    return {'file': target.name, 'readings': len(survey.readings)}


def distinct_sources(survey, rack):
    return sorted({(row.channel.value, row.source) for row in survey.rack(rack)})


def mount_counts(survey, rack):
    return dict(sorted(Counter(item.mount for item in survey.rack(rack)).items()))


def sequence_check(survey, rack, sequence):
    return [row.document() for row in survey.rack(rack) if row.sequence == sequence]


def phases(survey, rack):
    return dict(sorted(Counter(item.phase for item in survey.rack(rack)).items()))
