from dataclasses import dataclass
from ..instrument.contracts import Reading


@dataclass(frozen=True, slots=True)
class Pair:
    rack: str
    camera: str
    sequence: int
    earlier: Reading
    later: Reading

    @property
    def delta(self):
        return self.later.response - self.earlier.response

    def record(self):
        return {
            'rack': self.rack,
            'camera': self.camera,
            'sequence': self.sequence,
            'before': self.earlier.response,
            'after': self.later.response,
            'before_mount': self.earlier.mount,
            'after_mount': self.later.mount,
            'before_epoch': self.earlier.epoch,
            'after_epoch': self.later.epoch,
            'delta': self.delta,
        }


@dataclass(frozen=True, slots=True)
class Unmatched:
    rack: str
    camera: str
    sequence: int
    reason: str
    captures: tuple[tuple, ...]

    def record(self):
        return {
            'rack': self.rack,
            'camera': self.camera,
            'sequence': self.sequence,
            'reason': self.reason,
            'captures': [list(item) for item in self.captures],
        }


@dataclass(frozen=True, slots=True)
class Matches:
    pairs: tuple[Pair, ...]
    unmatched: tuple[Unmatched, ...]

    def record(self):
        return {
            'pairs': [pair.record() for pair in self.pairs],
            'unmatched': [reason.record() for reason in self.unmatched],
        }