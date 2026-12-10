"""Clock-normalized pairing of model observations with independent color-card reads.

The legacy ``pairing`` subsystem compares sample sequences inside one channel.  That is
unsafe after a lamp/mount move and a clock re-zero: sequence reuse proves neither the
source nor the time period.  This engine instead

1. projects every raw tick onto the unified clock scale with the calibrated table;
2. keeps the full evidence address (rack, camera, physical mount, phase, sequence);
3. pairs a model row only with a chart row from a *different* source;
4. accepts exactly one candidate within ``max_gap`` unified units;
5. leaves every ambiguous or clock-starved scope in an explicit undecidable state.
"""

from collections import defaultdict
from dataclasses import dataclass, replace

from ..clockwork.service import align
from ..clockwork.contracts import ClockMap
from ..instrument.contracts import Channel, Reading
from ..instrument.service import symbol
from .contracts import ClockPair, Unattributed

MAX_GAP = 2

REASON_CLOCK = 'clock-evidence-insufficient'
REASON_MISSING_CHART = 'missing-color-card'
REASON_NO_INDEPENDENT = 'no-independent-source-card'
REASON_NO_CANDIDATE = 'candidate-outside-time-window'
REASON_MULTIPLE = 'multiple-candidates'
REASON_AMBIGUOUS_CORRESPONDENCE = 'ambiguous-correspondence'
REASON_NO_MODEL = 'no-model-observation'

CLASS_WRONG_ERA_CARD = 'wrong-generation-old-card'


@dataclass(frozen=True, slots=True)
class TimedRow:
    reading: Reading
    unified_time: int | None
    clock_problem: str | None

    def capture_document(self) -> dict:
        document = self.reading.document()
        document['unified_time'] = self.unified_time
        if self.clock_problem is not None:
            document['clock_problem'] = self.clock_problem
        return document


def normalize(clocks: ClockMap, readings) -> tuple[TimedRow, ...]:
    normalized = []
    for row in readings:
        try:
            timed = align(clocks, row)
        except ValueError as problem:
            normalized.append(TimedRow(row, None, str(problem)))
        else:
            normalized.append(TimedRow(row, timed.unified_time, None))
    return tuple(normalized)


def _issue(key, reason, detail, members, classification=None) -> Unattributed:
    rack, camera, mount, phase, sequence = key
    return Unattributed(
        rack=rack, camera=camera, mount=mount, phase=phase, sequence=sequence,
        reason=reason, detail=detail,
        captures=tuple(item.capture_document() for item in members),
        classification=classification,
    )


def _nearest_distance(target: int, candidates) -> int | None:
    distances = [abs(target - item.unified_time) for item in candidates if item.unified_time is not None]
    return min(distances) if distances else None


def clock_pair(readings, clocks: ClockMap, *, rack: str | None = None,
               camera: str | None = None, max_gap: int = MAX_GAP):
    if type(max_gap) is not int or max_gap < 0:
        raise ValueError('max_gap must be a non-negative integer')
    if rack is not None:
        rack = symbol(rack, 'rack')
    if camera is not None:
        camera = symbol(camera, 'camera')

    selected = [
        row for row in readings
        if (rack is None or row.rack == rack) and (camera is None or row.camera == camera)
    ]
    timed = normalize(clocks, selected)
    groups: dict[tuple, list[TimedRow]] = defaultdict(list)
    for item in timed:
        row = item.reading
        groups[(row.rack, row.camera, row.mount, row.phase, row.sequence)].append(item)

    pairs: list[ClockPair] = []
    issues: list[Unattributed] = []
    tentative: list[tuple[ClockPair, TimedRow, TimedRow]] = []

    for key in sorted(groups):
        members = groups[key]
        uncalibrated = [item for item in members if item.unified_time is None]
        if uncalibrated:
            addresses = '; '.join(
                f"{item.reading.clock}/{item.reading.epoch}@{item.reading.tick}: {item.clock_problem}"
                for item in uncalibrated
            )
            issues.append(_issue(
                key, REASON_CLOCK,
                f'clock calibration missing or tick outside interval ({addresses}); '
                'the scope is held undecidable rather than compared on raw ticks',
                members,
            ))
            continue

        models = [item for item in members if item.reading.channel == Channel.MODEL]
        charts = [item for item in members if item.reading.channel == Channel.CHART]

        for model in models:
            model_row = model.reading
            independent = [card for card in charts if card.reading.source != model_row.source]
            same_source = [card for card in charts if card.reading.source == model_row.source]
            eligible = [
                card for card in independent
                if abs(card.unified_time - model.unified_time) <= max_gap
            ]
            if len(eligible) == 1:
                card = eligible[0]
                pair = ClockPair(
                    rack=key[0], camera=key[1], mount=key[2], phase=key[3], sequence=key[4],
                    model=model_row, chart=card.reading,
                    model_time=model.unified_time, chart_time=card.unified_time, max_gap=max_gap,
                )
                tentative.append((pair, model, card))
                continue

            if not charts:
                reason = REASON_MISSING_CHART
                detail = 'no color-card reading shares rack/camera/mount/phase/sequence'
                involved = [model]
            elif not independent:
                reason = REASON_NO_INDEPENDENT
                detail = (
                    f'only card source(s) {sorted({c.reading.source for c in same_source})} '
                    f'matches model source {model_row.source!r}; an independent meter source is required'
                )
                involved = [model, *charts]
            elif len(eligible) == 0:
                nearest = _nearest_distance(model.unified_time, independent)
                reason = REASON_NO_CANDIDATE
                detail = (
                    f'nearest independent card is {nearest} unified units away from model time '
                    f'{model.unified_time}; window is {max_gap}'
                )
                involved = [model, *independent]
            else:
                reason = REASON_MULTIPLE
                distances = sorted(abs(c.unified_time - model.unified_time) for c in eligible)
                detail = (
                    f'{len(eligible)} independent card candidates fall within {max_gap} units '
                    f'(distances {distances}); a unique correspondence is required'
                )
                involved = [model, *eligible]
            issues.append(_issue(key, reason, detail, tuple(involved)))

        if not models and charts:
            issues.append(_issue(
                key, REASON_NO_MODEL,
                'color-card capture has no model observation in the same rack/camera/mount/phase/sequence scope',
                charts,
            ))

    # One-to-one correspondence: a card may not be the unique partner of two model rows.
    usage: dict[tuple, int] = defaultdict(int)
    for pair, _model, card in tentative:
        usage[card.reading.capture_id] += 1
    for pair, model, card in tentative:
        if usage[card.reading.capture_id] > 1:
            issues.append(_issue(
                (pair.rack, pair.camera, pair.mount, pair.phase, pair.sequence),
                REASON_AMBIGUOUS_CORRESPONDENCE,
                f"card {list(card.reading.capture_id)} is the unique candidate for more than one model row",
                (model, card),
            ))
        else:
            pairs.append(pair)

    issues = _classify_wrong_era_strays(tuple(pairs), timed, issues, max_gap)
    return tuple(pairs), tuple(issues), tuple(timed)


def _classify_wrong_era_strays(pairs, timed, issues, max_gap):
    """Flag reused-sequence old cards stamped in a clock generation with no same-scope model."""
    if not pairs:
        return issues
    model_times_by_seq: dict[int, list[int]] = defaultdict(list)
    paired_card_addresses: dict[int, set[tuple[str, int]]] = defaultdict(set)
    for item in timed:
        if item.reading.channel == Channel.MODEL and item.unified_time is not None:
            model_times_by_seq[item.reading.sequence].append(item.unified_time)
    for pair in pairs:
        paired_card_addresses[pair.sequence].add((pair.chart.clock, pair.chart.epoch))

    classified = []
    for issue in issues:
        if issue.reason != REASON_NO_MODEL:
            classified.append(issue)
            continue
        updated = issue
        for capture in issue.captures:
            if capture.get('channel') != Channel.CHART.value:
                continue
            sequence = issue.sequence
            model_times = model_times_by_seq.get(sequence, [])
            unified = capture.get('unified_time')
            address = (capture['clock'], capture['epoch'])
            if not model_times or unified is None:
                continue
            nearest = min(abs(unified - moment) for moment in model_times)
            same_generation = address in paired_card_addresses.get(sequence, set())
            if nearest > max_gap and not same_generation:
                detail = (
                    f"{issue.detail} The capture reuses sequence {sequence} but carries clock generation "
                    f"{capture['clock']}/{capture['epoch']} at unified time {unified}; the nearest same-sequence "
                    f"model time is {nearest} units away and that generation never appears in a valid pair. "
                    'Raw ticks across clock re-zeroings are not comparable and sequence reuse does not prove '
                    'the same period; this wrong-generation old card is excluded from the net change.'
                )
                updated = replace(
                    issue,
                    classification=CLASS_WRONG_ERA_CARD,
                    detail=detail,
                )
                break
        classified.append(updated)
    return tuple(classified)
