from random import Random
from dataclasses import replace

from ..instrument.contracts import Channel, Reading


def generate(pairs, seed):
    random = Random(seed)
    for index in range(pairs):
        mount = f'mount-{index % 3}'
        camera = f'cam-{index % 4}'
        residue = random.randrange(-3, 4)
        initial = random.randrange(120, 200)
        for phase in ('before','after'):
            for channel in Channel:
                advance = 12 if phase == 'after' else 0
                response = initial + advance + (residue if channel == Channel.MODEL else 0)
                yield Reading('aisle', camera, mount, phase, channel, f'{camera}-{channel}',
                              f'{camera}-clock', int(phase == 'after'), index*5, index, response)


def alter_order(rows, seed):
    random = Random(seed)
    material = [*rows, *(row for row in rows if random.randrange(9) == 0)]
    random.shuffle(material)
    return material


def missing_chart(rows, index):
    return tuple(row for row in rows if not (row.sequence == index and row.phase == 'after' and row.channel == Channel.CHART))


def translated(rows, offset):
    return tuple(replace(row, response=row.response + offset) for row in rows)