from ..instrument.service import checked_int, symbol
from .contracts import Anchor, ClockMap


def parse_anchor(raw):
    if not isinstance(raw, dict) or set(raw) != {'clock', 'epoch', 'start', 'end', 'offset'}:
        raise ValueError('clock entry has mismatched fields')
    low = checked_int(raw, 'start', 0, 10**15)
    return Anchor(
        symbol(raw['clock'], 'clock'), checked_int(raw, 'epoch', 0, 10000), low,
        checked_int(raw, 'end', low, 10**15), checked_int(raw, 'offset', -10**15, 10**15),
    )


def parse(raw):
    if not isinstance(raw, dict) or not isinstance(raw.get('anchors'), list):
        raise ValueError('clock map needs an anchor list')
    name = symbol(raw.get('name'), 'name')
    anchors = {}
    if not 1 <= len(raw['anchors']) <= 2000:
        raise ValueError('clock anchor count outside allowed tolerance')
    for document in raw['anchors']:
        anchor = parse_anchor(document)
        if anchor.address in anchors:
            raise ValueError('ambiguous clock epoch')
        anchors[anchor.address] = anchor
    return ClockMap(name, anchors)