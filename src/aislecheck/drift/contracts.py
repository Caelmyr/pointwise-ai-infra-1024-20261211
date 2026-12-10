from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True, slots=True)
class ChannelDelta:
    count: int
    total: int
    squares: int
    smallest: int | None
    largest: int | None

    def mean(self):
        return Fraction(self.total, self.count) if self.count else None

    def spread(self):
        if self.count < 2:
            return None
        return Fraction(self.squares*self.count - self.total*self.total, self.count*(self.count-1))

    def exact(self, value):
        return str(value) if value is not None else None

    def message(self):
        return {
            'pairs': self.count,
            'sum': self.total,
            'mean_delta': self.exact(self.mean()),
            'sample_variance': self.exact(self.spread()),
            'range': [self.smallest, self.largest],
        }


@dataclass(frozen=True, slots=True)
class Diagnostic:
    rack: str
    camera: str
    model: ChannelDelta
    chart: ChannelDelta
    disposition: str

    def message(self):
        return {
            'rack': self.rack,
            'camera': self.camera,
            'model': self.model.message(),
            'chart': self.chart.message(),
            'disposition': self.disposition,
        }