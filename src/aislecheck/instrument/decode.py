import json
import re

from .contracts import Channel, Reading

TOKEN = re.compile(r'[a-z][a-z0-9-]{0,29}')
FIELDS = {'rack','camera','mount','phase','channel','source','clock','epoch','tick','sequence','response'}


def symbol(value, field):
    if not isinstance(value, str) or not TOKEN.fullmatch(value):
        raise ValueError(f'invalid {field}')
    return value


def checked_int(document, field, low, high):
    value = document.get(field)
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{field} must be between {low} and {high}')
    return value


def decode(raw):
    if not isinstance(raw, dict) or set(raw) != FIELDS:
        raise ValueError('reading has mismatched fields')
    phase = raw['phase']
    if phase not in ('before', 'after'):
        raise ValueError('invalid lamp phase')
    return Reading(
        symbol(raw['rack'], 'rack'), symbol(raw['camera'], 'camera'), symbol(raw['mount'], 'mount'),
        phase, Channel(raw['channel']), symbol(raw['source'], 'source'), symbol(raw['clock'], 'clock'),
        checked_int(raw, 'epoch', 0, 10000), checked_int(raw, 'tick', 0, 10**15),
        checked_int(raw, 'sequence', 0, 10**10), checked_int(raw, 'response', -10000, 10000),
    )


def records(lines):
    for index, line in enumerate(lines, 1):
        if not line.strip():
            continue
        if len(line) > 4096:
            raise ValueError(f'reading line {index} too long')
        try:
            yield decode(json.loads(line))
        except ValueError as problem:
            raise ValueError(f'reading line {index}: {problem}') from problem