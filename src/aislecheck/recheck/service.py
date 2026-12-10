"""Clock-normalized net-change diagnosis and the single-choice recheck plan."""

from fractions import Fraction

from ..clockwork.service import digest
from ..clockwork.contracts import ClockMap
from ..instrument.contracts import Survey
from .contracts import ClockPair
from .pairs import MAX_GAP, clock_pair

HISTORICAL = 'historical'
ACTIVE = 'active'

PROMISE = {
    HISTORICAL: 'historical-comparability',
    ACTIVE: 'active-certification',
}

STRATEGY_TEXT = {
    HISTORICAL: (
        '在仍有安装条件的旧机械位置完成历史可比性复验，继续保留旧序列可比性；'
        '现用位置仍缺认证。'
    ),
    ACTIVE: (
        '给已投入运行的新位置补现行认证，恢复现位采用；旧位置趋势还需补证。'
    ),
}


def exact(value: Fraction | int | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, int):
        return str(value)
    return str(value.numerator) if value.denominator == 1 else f'{value.numerator}/{value.denominator}'


def _leg(pairs: tuple[ClockPair, ...], phase: str) -> dict | None:
    legs = [pair for pair in pairs if pair.phase == phase]
    if not legs:
        return None
    models = [Fraction(pair.model.response) for pair in legs]
    charts = [Fraction(pair.chart.response) for pair in legs]
    residuals = [Fraction(pair.residual) for pair in legs]
    return {
        'phase': phase,
        'pair_count': len(legs),
        'model_mean_exact': exact(sum(models, Fraction(0)) / len(models)),
        'chart_mean_exact': exact(sum(charts, Fraction(0)) / len(charts)),
        'residual_mean_exact': exact(sum(residuals, Fraction(0)) / len(residuals)),
        'scopes': [
            {
                'pair_index': index,
                'rack': pair.rack,
                'camera': pair.camera,
                'mount': pair.mount,
                'sequence': pair.sequence,
                'model_clock': f'{pair.model.clock}/{pair.model.epoch}',
                'chart_clock': f'{pair.chart.clock}/{pair.chart.epoch}',
                'model_unified_time': pair.model_time,
                'chart_unified_time': pair.chart_time,
                'gap_units': pair.gap,
            }
            for index, pair in enumerate(pairs) if pair.phase == phase
        ],
    }


def _net(pairs: tuple[ClockPair, ...]) -> dict:
    before = _leg(pairs, 'before')
    after = _leg(pairs, 'after')
    if before is None or after is None:
        return {
            'computable': False,
            'rule': 'net shift of model-minus-independent-chart residual from before to after',
            'before': before,
            'after': after,
            'net_residual_change_exact': None,
            'interpretation': 'missing a comparable before or after leg; net change stays undecidable',
        }
    model_change = Fraction(after['model_mean_exact']) - Fraction(before['model_mean_exact'])
    chart_change = Fraction(after['chart_mean_exact']) - Fraction(before['chart_mean_exact'])
    net = Fraction(after['residual_mean_exact']) - Fraction(before['residual_mean_exact'])
    if net == 0:
        interpretation = (
            'net residual change is zero: the model rise tracks the independent color-card change, '
            'so the visible response increase is explained by the shared lamp/environment change'
        )
    elif net > 0:
        interpretation = (
            f'model stays {exact(net)} response units above the independent card after normalization: '
            'a model-specific positive net change beyond the common environment'
        )
    else:
        interpretation = (
            f'model falls {exact(-net)} response units relative to the independent card: '
            'a model-specific negative net change beyond the common environment'
        )
    return {
        'computable': True,
        'rule': (
            'each leg pairs model with an independent-source chart inside the same '
            'rack/camera/mount/phase/sequence scope at |unified time delta| <= max_gap; '
            'net = shift of (model.response - chart.response) from the before leg to the after leg'
        ),
        'before': before,
        'after': after,
        'model_change_exact': exact(model_change),
        'chart_change_exact': exact(chart_change),
        'net_residual_change_exact': exact(net),
        'interpretation': interpretation,
    }


def _options(pairs: tuple[ClockPair, ...]) -> list[dict]:
    """Evidence-backed appointment promises, one per physical position that has a valid leg."""
    anchors = {HISTORICAL: ('before', HISTORICAL), ACTIVE: ('after', ACTIVE)}
    options = []
    for choice, (phase, _label) in anchors.items():
        leg = next((pair for pair in pairs if pair.phase == phase), None)
        if leg is None:
            continue
        pair_index = next(index for index, pair in enumerate(pairs) if pair is leg)
        options.append({
            'choice': choice,
            'promise': PROMISE[choice],
            'title': '旧机械位置历史可比性复验' if choice == HISTORICAL else '新位置现行认证',
            'commitment': STRATEGY_TEXT[choice],
            'evidence_ready': True,
            'rack': leg.rack,
            'camera': leg.camera,
            'mount': leg.mount,
            'phase': leg.phase,
            'sequence': leg.sequence,
            'expected_clock': leg.chart.clock,
            'expected_epoch': leg.chart.epoch,
            'expected_source': leg.chart.source,
            'evidence_pair_index': pair_index,
            'evidence': {
                'model_unified_time': leg.model_time,
                'chart_unified_time': leg.chart_time,
                'gap_units': leg.gap,
                'residual_model_minus_chart': leg.residual,
            },
            'seal_rule': 'one service kit seal binds exactly one mount; the filed return must carry '
                         'this appointment mount, clock generation and independent source',
        })
    return options


def diagnose(survey: Survey, clocks: ClockMap, *, rack: str | None = None,
              camera: str | None = None, max_gap: int = MAX_GAP,
              material: str | None = None, mapping: str | None = None) -> dict:
    pairs, issues, _timed = clock_pair(
        survey.readings, clocks, rack=rack, camera=camera, max_gap=max_gap,
    )
    documents = [pair.document(index) for index, pair in enumerate(pairs)]
    net = _net(pairs)
    options = _options(pairs)
    captured = sum(len(issue.captures) for issue in issues)
    wrong_era = [issue.document() for issue in issues if issue.classification == 'wrong-generation-old-card']
    return {
        'command': 'net-change',
        'material': material,
        'clock_map': clocks.name,
        'clock_table': mapping,
        'clock_digest': digest(clocks),
        'max_gap_units': max_gap,
        'filter': {'rack': rack, 'camera': camera},
        'readings': len(survey.readings),
        'pairs': documents,
        'pair_count': len(pairs),
        'net': net,
        'unattributed': [issue.document() for issue in issues],
        'wrong_generation_cards': wrong_era,
        'unattributed_capture_count': captured,
        'comparable_reading_count': 2 * len(pairs),
        'options': options,
        'choices': [option['choice'] for option in options],
    }


def select_option(report: dict, choice: str) -> dict:
    if choice not in PROMISE:
        raise ValueError(f"choice must be one of {sorted(PROMISE)}")
    for option in report['options']:
        if option['choice'] == choice:
            return option
    raise ValueError(
        f"choice {choice!r} has no clock-paired comparable evidence in this diagnosis; "
        'the appointment cannot bind that promise while evidence is undecidable'
    )
