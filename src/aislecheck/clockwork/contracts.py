from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Anchor:
    clock: str
    epoch: int
    minimum_tick: int
    maximum_tick: int
    offset: int

    @property
    def address(self):
        return self.clock, self.epoch

    def project(self, tick):
        if not self.minimum_tick <= tick <= self.maximum_tick:
            raise ValueError('reading outside the measured clock interval')
        return tick + self.offset

    def document(self):
        return {
            'clock': self.clock,
            'epoch': self.epoch,
            'start': self.minimum_tick,
            'end': self.maximum_tick,
            'offset': self.offset,
        }


@dataclass(frozen=True, slots=True)
class TimedReading:
    reading: object
    unified_time: int
    calibration: str

    def document(self):
        return {
            **self.reading.document(),
            'unified_time': self.unified_time,
            'calibration': self.calibration,
        }


@dataclass(frozen=True, slots=True)
class ClockMap:
    name: str
    anchors: dict[tuple[str, int], Anchor]

    def document(self):
        return {
            'name': self.name,
            'anchors': [self.anchors[key].document() for key in sorted(self.anchors)],
        }