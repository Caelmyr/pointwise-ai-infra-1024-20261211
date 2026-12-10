from time import perf_counter
import tracemalloc

from ..drift.service import report
from ..instrument.service import collect
from .contracts import Replay, Timing
from .scenes import alter_order, generate, missing_chart, translated


def bench(pairs, cycles, seed=11):
    if not 1 <= pairs <= 12000 or not 1 <= cycles <= 24:
        raise ValueError('invalid benchmark size')
    fixtures = tuple(generate(pairs, seed))
    elapsed = []
    tracemalloc.start()
    try:
        for _ in range(cycles):
            start = perf_counter()
            stage = collect(fixtures)
            result = report(stage, 'aisle', 3)
            elapsed.append(perf_counter() - start)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    return Timing(len(fixtures), tuple(elapsed), peak, len(result['model_pairs']['pairs'])).describe()


def replay(pairs, attempts, seed):
    if not 2 <= pairs <= 2000 or not 1 <= attempts <= 120:
        raise ValueError('invalid perturbation dimensions')
    fixtures = tuple(generate(pairs, seed))
    outliers = []
    largest = 0
    for number in range(attempts):
        changed = missing_chart(fixtures, number % pairs)
        canonical = report(collect(changed), 'aisle', 3)
        capture = collect(alter_order(changed, seed+number))
        largest = max(largest, capture.repeat_count)
        if report(capture, 'aisle', 3) != canonical:
            outliers.append(number)
    return Replay(seed, attempts, tuple(outliers), largest).describe()


def offset_parity(pairs, offset, seed):
    if not 1 <= pairs <= 2_000 or not -9000 <= offset <= 9000:
        raise ValueError('invalid translation dimensions')
    fixtures = tuple(generate(pairs, seed))
    baseline = report(collect(fixtures), 'aisle', 3)
    modified = report(collect(translated(fixtures, offset)), 'aisle', 3)
    return {'offset': offset, 'same': baseline['cameras'] == modified['cameras'], 'pairs': pairs}


def sweep_offsets(pairs, offsets, seed):
    if not offsets or len(offsets) > 25:
        raise ValueError('invalid offset sweep')
    return {'seed': seed, 'results': [offset_parity(pairs, offset, seed) for offset in offsets]}


def omission_matrix(pairs, seed):
    if not 2 <= pairs <= 100:
        raise ValueError('omission matrix outside range')
    fixtures = tuple(generate(pairs, seed))
    samples = []
    for position in range(pairs):
        missing = missing_chart(fixtures, position)
        summary = report(collect(missing), 'aisle', 3)
        samples.append({
            'omitted': position,
            'model_pairs': len(summary['model_pairs']['pairs']),
            'chart_pairs': len(summary['chart_pairs']['pairs']),
            'chart_gaps': summary['integrity']['chart']['unobserved'],
        })
    return {'baseline_pairs': pairs, 'samples': samples}


def timing_scales(initial, cycles, levels):
    if not 1 <= levels <= 8 or not 1 <= initial <= 12000//2**(levels-1):
        raise ValueError('timing scale out of range')
    rows = []
    for exponent in range(levels):
        slices = initial * 2**exponent
        measured = bench(slices, cycles)
        rows.append({'expected_pairs': slices, 'measurements': measured})
    return {'series': rows}


def investigate(pairs, seed):
    original = tuple(generate(pairs, seed))
    observed = report(collect(original), 'aisle', 3)
    reordered = collect(alter_order(original, seed))
    return {
        'seed': seed,
        'rows': len(original),
        'camera_count': len(observed['cameras']),
        'same_after_redelivery': observed == report(reordered, 'aisle', 3),
        'redelivered': reordered.repeat_count,
        'eligible_positions': sorted({row.mount for row in original}),
    }
