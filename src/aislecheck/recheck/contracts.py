from dataclasses import dataclass

from ..instrument.contracts import Reading


@dataclass(frozen=True, slots=True)
class ClockPair:
    """A model observation and one independent color-card reading bound by calibrated time."""

    rack: str
    camera: str
    mount: str
    phase: str
    sequence: int
    model: Reading
    chart: Reading
    model_time: int
    chart_time: int
    max_gap: int

    @property
    def gap(self) -> int:
        return abs(self.model_time - self.chart_time)

    @property
    def residual(self) -> int:
        """Model response relative to the independent card on the same evidence scope."""
        return self.model.response - self.chart.response

    @staticmethod
    def coordinate(row: Reading, unified_time: int) -> dict:
        return {
            'source': row.source,
            'channel': row.channel.value,
            'clock': row.clock,
            'epoch': row.epoch,
            'tick': row.tick,
            'unified_time': unified_time,
            'response': row.response,
        }

    def document(self, index: int) -> dict:
        return {
            'pair_index': index,
            'rack': self.rack,
            'camera': self.camera,
            'mount': self.mount,
            'phase': self.phase,
            'sequence': self.sequence,
            'gap_units': self.gap,
            'max_gap_units': self.max_gap,
            'model': self.coordinate(self.model, self.model_time),
            'chart': self.coordinate(self.chart, self.chart_time),
            'residual_model_minus_chart': self.residual,
        }


@dataclass(frozen=True, slots=True)
class Unattributed:
    """An evidence scope that cannot be turned into a comparable model/card pair."""

    rack: str
    camera: str
    mount: str
    phase: str
    sequence: int
    reason: str
    detail: str
    captures: tuple[dict, ...]
    classification: str | None = None

    def document(self) -> dict:
        return {
            'rack': self.rack,
            'camera': self.camera,
            'mount': self.mount,
            'phase': self.phase,
            'sequence': self.sequence,
            'reason': self.reason,
            'classification': self.classification,
            'detail': self.detail,
            'captures': list(self.captures),
        }
