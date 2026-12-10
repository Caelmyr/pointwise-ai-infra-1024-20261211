from dataclasses import dataclass
from enum import StrEnum


class Channel(StrEnum):
    MODEL = 'model'
    CHART = 'chart'


@dataclass(frozen=True, slots=True)
class Reading:
    rack: str
    camera: str
    mount: str
    phase: str
    channel: Channel
    source: str
    clock: str
    epoch: int
    tick: int
    sequence: int
    response: int

    def document(self):
        return dict(zip(
            ('rack', 'camera', 'mount', 'phase', 'channel', 'source', 'clock', 'epoch', 'tick', 'sequence', 'response'),
            (self.rack, self.camera, self.mount, self.phase, self.channel.value, self.source,
             self.clock, self.epoch, self.tick, self.sequence, self.response),
            strict=True,
        ))

    @property
    def capture_id(self):
        return self.source, self.clock, self.epoch, self.tick

    @property
    def diagnostic_address(self):
        return self.rack, self.camera, self.mount, self.phase, self.channel.value


@dataclass(frozen=True, slots=True)
class Survey:
    readings: tuple[Reading, ...]
    repeat_count: int

    def groups(self):
        return tuple(sorted({row.rack for row in self.readings}))

    def rack(self, name):
        return tuple(row for row in self.readings if row.rack == name)