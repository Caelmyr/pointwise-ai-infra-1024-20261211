from ..pairing.service import issues, matched_epochs, scan_rack
from .summary import combine, summarize, summary


def report(survey, rack, threshold):
    if type(threshold) is not int or not 1 <= threshold <= 10_000:
        raise ValueError('invalid alert threshold')
    model = scan_rack(survey, rack)
    chart = scan_rack(survey, rack, 'chart')
    cameras = list(combine(summary(model), summary(chart), threshold))
    return {
        'rack': rack,
        'threshold': threshold,
        'cameras': [row.message() for row in cameras],
        'model_pairs': model.record(),
        'chart_pairs': chart.record(),
        'integrity': {'model': issues(model), 'chart': issues(chart)},
    }


def review_rack(survey, rack):
    model = scan_rack(survey, rack)
    chart = scan_rack(survey, rack, 'chart')
    return {
        'rack': rack,
        'model_epochs': matched_epochs(model),
        'chart_epochs': matched_epochs(chart),
        'model_gaps': [item.record() for item in model.unmatched],
        'chart_gaps': [item.record() for item in chart.unmatched],
    }


def rank_work(survey, threshold):
    out = []
    for rack in survey.groups():
        for item in report(survey, rack, threshold)['cameras']:
            if item['disposition'] == 'open-recheck':
                out.append(item)
    return out


def camera_distribution(survey, rack, channel):
    matching = scan_rack(survey, rack, channel)
    distribution = summary(matching)
    return {
        'rack': rack,
        'channel': channel,
        'cameras': {camera: entry.message() for (_, camera), entry in sorted(distribution.items())},
    }


def split_signs(survey, rack, channel):
    groups = {}
    for pair in scan_rack(survey, rack, channel).pairs:
        signs = groups.setdefault(pair.camera, {'increase': 0, 'decrease': 0, 'flat': 0})
        if pair.delta > 0:
            signs['increase'] += 1
        elif pair.delta < 0:
            signs['decrease'] += 1
        else:
            signs['flat'] += 1
    return groups


def compare_clean_groups(first, second, rack, channel):
    left = camera_distribution(first, rack, channel)
    right = camera_distribution(second, rack, channel)
    earlier = left['cameras']
    later = right['cameras']
    return {
        'rack': rack,
        'channel': channel,
        'unchanged': [name for name in sorted(earlier.keys() & later.keys()) if earlier[name] == later[name]],
        'changed': [name for name in sorted(earlier.keys() | later.keys()) if earlier.get(name) != later.get(name)],
    }


def scope_counts(survey, rack):
    return {channel: len(scan_rack(survey, rack, channel).pairs) for channel in ('model','chart')}


def focused_report(survey, rack, camera, threshold):
    shutter = report(survey, rack, threshold)
    partners = [record for record in shutter['cameras'] if record['camera'] == camera]
    if not partners:
        raise ValueError('camera not present in paired observations')
    return {'rack': rack, 'camera': partners[0], 'integrity': shutter['integrity']}
