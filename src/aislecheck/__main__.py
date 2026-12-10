import argparse
import json
from tempfile import TemporaryDirectory
import sys

from .commands import Desk
from .validation.service import bench, offset_parity, omission_matrix, replay, timing_scales


def run_demo():
    with TemporaryDirectory() as work:
        app = Desk(work)
        summary = app.paired('fixtures/one-mount.jsonl', 'aisle', 5)
        app.kit('kit-demo', 'aisle', 'eye', 'old', 'old')
        app.reserve('kit-demo', 'old', 'check-demo')
        app.open('kit-demo', 7)
        certificate = app.return_certificate('check-demo', 'fixtures/old-return.json')
        return {'diagnostic': summary, 'certificate': certificate, 'order': app.order('check-demo')}


def parser():
    executable = argparse.ArgumentParser(description='Inspect shelf vision and manage relamp rechecks')
    executable.add_argument('--state', default='state')
    group = executable.add_subparsers(dest='action', required=True)
    commands = {
        'scope': ('material', 'rack', 'mount'), 'clip': ('material', 'rack', 'mount', 'output'),
        'alignment': ('material', 'mapping'), 'sequence-audit': ('material', 'rack', 'channel'),
        'directions': ('material', 'rack', 'channel'), 'diff': ('first', 'second', 'rack', 'channel'),
        'access-plan': ('kit',), 'availability': ('rack',),
        'scan': ('material',), 'clocks': ('material', 'mapping'), 'clock-diff': ('first', 'second'),
        'paired': ('material', 'rack'), 'survey': ('material', 'channel'), 'review': ('material', 'rack'),
        'recommendations': ('material',), 'net-change': ('material', 'mapping'),
        'kit': ('kit','rack','camera','previous','active'),
        'reserve': ('kit','mount','order'), 'open': ('kit','sequence'), 'return': ('order','certificate'),
        'permit': ('kit',), 'order': ('order',), 'operations': ('rack',), 'outstanding': (), 'demo': (),
    }
    for action, fields in commands.items():
        sub = group.add_parser(action)
        for field in fields:
            sub.add_argument(field, type=int if field == 'sequence' else str)
        if action in ('paired','recommendations'):
            sub.add_argument('--threshold', type=int, default=5)
        if action == 'net-change':
            sub.add_argument('--rack', default=None)
            sub.add_argument('--camera', default=None)
            sub.add_argument('--max-gap', dest='max_gap', type=int, default=2)
        if action == 'open':
            sub.add_argument('--promise', default=None,
                             help='explicit recheck promise, e.g. historical-comparability')
            sub.add_argument('--expected-clock', dest='expected_clock', default=None,
                             help='appointed color-card clock name the return must carry')
            sub.add_argument('--expected-epoch', dest='expected_epoch', type=int, default=None,
                             help='appointed clock generation (epoch) the return must carry')
            sub.add_argument('--expected-source', dest='expected_source', default=None,
                             help='appointed independent evidence source, e.g. meter')
    schedule = group.add_parser('schedule',
                                help='run the clock-paired diagnosis and bind one explicit strategy to an appointment')
    schedule.add_argument('material')
    schedule.add_argument('mapping')
    schedule.add_argument('--kit', required=True)
    schedule.add_argument('--rack', default='aisle')
    schedule.add_argument('--camera', default='eye')
    schedule.add_argument('--previous', default='old')
    schedule.add_argument('--active', default='active')
    schedule.add_argument('--order', required=True)
    schedule.add_argument('--choice', required=True, choices=('historical', 'active'))
    schedule.add_argument('--sequence', type=int, default=None)
    schedule.add_argument('--max-gap', dest='max_gap', type=int, default=2)
    loadtest = group.add_parser('bench')
    loadtest.add_argument('--pairs', type=int, default=800)
    loadtest.add_argument('--cycles', type=int, default=5)
    fuzz = group.add_parser('fault-replay')
    fuzz.add_argument('--pairs', type=int, default=100)
    fuzz.add_argument('--seed', type=int, default=29)
    fuzz.add_argument('--attempts', type=int, default=12)
    shift = group.add_parser('offset')
    shift.add_argument('--pairs', type=int, default=24)
    shift.add_argument('--offset', type=int, default=128)
    shift.add_argument('--seed', type=int, default=29)
    omission = group.add_parser('omission-matrix')
    omission.add_argument('--pairs', type=int, default=10)
    omission.add_argument('--seed', type=int, default=29)
    scales = group.add_parser('timing-scales')
    scales.add_argument('--initial', type=int, default=24)
    scales.add_argument('--cycles', type=int, default=4)
    scales.add_argument('--levels', type=int, default=4)
    server = group.add_parser('serve')
    server.add_argument('--host', default='127.0.0.1')
    server.add_argument('--port', type=int, default=8080)
    return executable


def main(argv=None):
    flags = vars(parser().parse_args(argv))
    app = Desk(flags.pop('state'))
    action = flags.pop('action')
    try:
        if action == 'serve':
            from .readers import serve
            serve(app, **flags)
            return 0
        if action == 'demo':
            result = run_demo()
        elif action in ('bench', 'fault-replay', 'offset', 'omission-matrix', 'timing-scales'):
            operations = {'bench': bench, 'fault-replay': replay, 'offset': offset_parity,
                          'omission-matrix': omission_matrix, 'timing-scales': timing_scales}
            result = operations[action](**flags)
        else:
            name = 'return_certificate' if action == 'return' else action.replace('-', '_')
            result = getattr(app, name)(**flags)
    except (ValueError, OSError) as error:
        print(json.dumps({'error': str(error)}), file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
