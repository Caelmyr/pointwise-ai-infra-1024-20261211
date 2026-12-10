from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Timing:
    records: int
    elapsed: tuple[float, ...]
    memory: int
    completed: int

    def describe(self):
        measured = sorted(self.elapsed)
        count = len(measured)
        p95 = measured[(95*count + 99)//100 - 1]
        return {
            'records': self.records,
            'cycles': count,
            'p95_ms': p95 * 1000,
            'peak_bytes': self.memory,
            'throughput_per_s': self.records * count / sum(measured),
            'complete_pairs': self.completed,
        }


@dataclass(frozen=True, slots=True)
class Replay:
    seed: int
    attempts: int
    conflicts: tuple[int, ...]
    maximum_copies: int

    def describe(self):
        return {
            'seed': self.seed,
            'attempts': self.attempts,
            'divergent': len(self.conflicts),
            'trials': list(self.conflicts),
            'largest_repeat_count': self.maximum_copies,
        }