#!/usr/bin/env python3
"""Command-level verification for the relamp mount/clock-generation recheck workflow.

Runs the real CLI as fresh subprocesses (so every step is a process restart with the
SQLite state on disk), reproduces the diagnosis difference on the two sampling files
with the shared clock table, then for ONE appointment:

  1. files the other position's otherwise-legal certificate -> must be rejected;
  2. reads the same work order back -> still open, no certificate;
  3. files the actual appointment position's certificate -> must close;
  4. reads the order again -> closed with the matching promise and certificate.

It exercises both strategy choices (historical old-position continuity and active
new-position certification) on the SAME CLI/workbench implementation, using separate
state directories and separate one-seal kits.

Usage: python3 scripts/verify_shift_flow.py [state-root]
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'src'
FIXTURES = ROOT / 'fixtures'
CLOCKS = FIXTURES / 'timebases.json'
MOVE_MOUNT = FIXTURES / 'moved-mount.jsonl'
MOVE_MODEL = FIXTURES / 'moved-model.jsonl'
OLD_RETURN = FIXTURES / 'old-return.json'
ACTIVE_RETURN = FIXTURES / 'active-return.json'

ENV = os.environ.copy()
ENV['PYTHONPATH'] = str(SRC) + (os.pathsep + ENV['PYTHONPATH'] if ENV.get('PYTHONPATH') else '')

FAILURES = []


def check(condition, message):
    mark = 'PASS' if condition else 'FAIL'
    print(f'  [{mark}] {message}')
    if not condition:
        FAILURES.append(message)


def run_cli(state, *args, expect_rc=0, quiet=False):
    command = [sys.executable, '-m', 'aislecheck', '--state', str(state), *args]
    printed = ' '.join(str(part) for part in args)
    if not quiet:
        print(f'\n$ aislecheck --state {state} {printed}')
    proc = subprocess.run(command, cwd=ROOT, env=ENV, text=True,
                          capture_output=True, timeout=120)
    if not quiet:
        if proc.stdout.strip():
            print(proc.stdout.strip())
        if proc.stderr.strip():
            print('  stderr:', proc.stderr.strip())
    if proc.returncode != expect_rc:
        raise AssertionError(
            f'command rc={proc.returncode} expected {expect_rc}: {printed}\n'
            f'stdout={proc.stdout}\nstderr={proc.stderr}'
        )
    if expect_rc == 0:
        return json.loads(proc.stdout)
    return json.loads(proc.stderr)


def diagnose(material, state):
    return run_cli(state, 'net-change', str(material), str(CLOCKS), '--rack', 'aisle', quiet=True)


def verify_promise(*, label, material, choice, kit, order, state, wrong_cert, right_cert,
                   expected_net, expected_mount, expected_epoch):
    print('\n' + '=' * 78)
    print(f'SCENARIO {label}: choice={choice} kit={kit} order={order} state={state}')
    print('=' * 78)

    report = diagnose(material, state)
    net = report['net']
    print(f"  diagnosis net residual change = {net['net_residual_change_exact']} "
          f"(model {net['model_change_exact']}, card {net['chart_change_exact']})")
    check(net['computable'], 'net change is computable from clock-paired evidence')
    check(net['net_residual_change_exact'] == expected_net,
          f'{material.name} net change {net["net_residual_change_exact"]} == {expected_net}')
    wrong_era = report['wrong_generation_cards']
    check(len(wrong_era) == 1, 'exactly one wrong-generation old card is flagged')
    if wrong_era:
        capture = wrong_era[0]['captures'][0]
        check(capture['clock'] == 'cardclock' and capture['epoch'] == 3
              and capture['unified_time'] == 2604,
              f"wrong-era card identified as cardclock/3 unified {capture.get('unified_time')} "
              f"(raw tick {capture['tick']}) and excluded")
    option = next(o for o in report['options'] if o['choice'] == choice)
    check(option['mount'] == expected_mount and option['expected_epoch'] == expected_epoch
          and option['expected_clock'] == 'cardclock' and option['expected_source'] == 'meter',
          f"diagnosis option binds {option['promise']} to "
          f"{option['mount']}/cardclock/{option['expected_epoch']}/meter seq {option['sequence']}")

    # ---- explicit diagnosis-driven appointment via the extended work-order interface ----
    run_cli(state, 'kit', kit, 'aisle', 'eye', 'old', 'active')
    permit = run_cli(state, 'reserve', kit, option['mount'], order)
    check(permit['reserved_mount'] == expected_mount and permit['reservation'] == order,
          f"reservation fixes the one seal to position {expected_mount}")
    opened = run_cli(
        state, 'open', kit, str(option['sequence']),
        '--promise', option['promise'],
        '--expected-clock', option['expected_clock'],
        '--expected-epoch', str(option['expected_epoch']),
        '--expected-source', option['expected_source'],
    )
    check(opened['status'] == 'open' and opened['promise'] == option['promise'],
          f"work order {order} opened with explicit promise {option['promise']}")

    # ---- restart #1 (new process): the OTHER position's legal certificate ----
    error = run_cli(state, 'return', order, str(wrong_cert), expect_rc=2)
    message = error.get('error', '')
    check('appointment gate' in message, 'wrong-position return is rejected by the receiver gate')
    check('position mount' in message and f"appointment position '{expected_mount}'" in message,
          'gate checks the original appointment position even though rack/camera/sequence match')
    check('clock generation' in message, 'gate also checks the appointed clock generation')

    after_wrong = run_cli(state, 'order', order)
    check(after_wrong['status'] == 'open', 'wrong return did not close the work order')
    check(after_wrong['certificate'] is None, 'wrong return was not appended as a certificate')
    pending = run_cli(state, 'outstanding')['pending']
    check(any(item['work_order'] == order for item in pending), 'order remains in outstanding list')

    # ---- restart #2 (new process): the actual appointment position's certificate ----
    receipt = run_cli(state, 'return', order, str(right_cert))
    expected_return_id = right_cert.stem.replace('-return', '-card')
    check(receipt['return'] == expected_return_id,
          f"legal {right_cert.name} filed as {receipt['return']}")

    closed = run_cli(state, 'order', order)
    check(closed['status'] == 'closed', 'matching certificate closes the work order')
    check(closed['promise'] == option['promise'],
          f'readback shows the fulfilled promise {closed["promise"]}')
    cert = closed['certificate']
    check(cert is not None and cert['mount'] == expected_mount
          and cert['clock'] == 'cardclock' and cert['epoch'] == expected_epoch
          and cert['source'] == 'meter' and cert['rack'] == 'aisle' and cert['camera'] == 'eye'
          and cert['sequence'] == 7,
          'readback certificate carries exactly the appointment position/clock generation/source')

    reread = run_cli(state, 'order', order)
    check(reread == closed, 'closed order and certificate are stable on re-read after restart')
    check(run_cli(state, 'outstanding')['pending'] == [], 'no outstanding orders remain')
    permit_after = run_cli(state, 'permit', kit)
    check(permit_after['reserved_mount'] == expected_mount
          and permit_after['reservation'] == order and permit_after['available'] is False,
          'permit readback proves the seal stayed bound to this one position/order')

    # The same seal must not complete the other position under a second order.
    other_order = order + '-other-position'
    error2 = run_cli(state, 'reserve', kit, 'active' if expected_mount == 'old' else 'old',
                     other_order, expect_rc=2)
    check('committed' in error2.get('error', ''), 'one seal cannot be moved to the other position')


def main():
    state_root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix='aisle-shift-verify-'))
    state_root.mkdir(parents=True, exist_ok=True)
    print(f'state root: {state_root}')

    # ---- Required command-level reproduction of the diagnostic difference ----
    print('\n' + '=' * 78)
    print('STEP 1  reproduce the diagnostic difference with both samples + timebases')
    print('=' * 78)
    net_state = state_root / 'net-diagnosis'
    mount_report = diagnose(MOVE_MOUNT, net_state)
    model_report = diagnose(MOVE_MODEL, net_state)
    print('\ncomparison (identical model channel change, different independent card leg):')
    print(f"  moved-mount.jsonl : model_change={mount_report['net']['model_change_exact']} "
          f"chart_change={mount_report['net']['chart_change_exact']} "
          f"NET={mount_report['net']['net_residual_change_exact']}")
    print(f"  moved-model.jsonl: model_change={model_report['net']['model_change_exact']} "
          f"chart_change={model_report['net']['chart_change_exact']} "
          f"NET={model_report['net']['net_residual_change_exact']}")
    check(mount_report['net']['model_change_exact'] == model_report['net']['model_change_exact'] == '12',
          'both inputs share the same raw model channel change (+12)')
    check(mount_report['net']['net_residual_change_exact'] == '0'
          and model_report['net']['net_residual_change_exact'] == '8',
          'after excluding the wrong-era card the verifiable net changes differ: 0 vs 8')

    # ---- Required sequence: ONE historical appointment, cross cert then right cert ----
    verify_promise(
        label='REQUIRED (old-position historical comparability)',
        material=MOVE_MOUNT, choice='historical',
        kit='shift', order='recheck-one', state=state_root / 'historical',
        wrong_cert=ACTIVE_RETURN, right_cert=OLD_RETURN,
        expected_net='0', expected_mount='old', expected_epoch=1,
    )

    # ---- Same workbench, the alternative explicit choice (new active certification) ----
    verify_promise(
        label='ALTERNATIVE (active-position current certification), same workbench',
        material=MOVE_MODEL, choice='active',
        kit='shift-active', order='cert-active', state=state_root / 'active',
        wrong_cert=OLD_RETURN, right_cert=ACTIVE_RETURN,
        expected_net='8', expected_mount='active', expected_epoch=2,
    )

    print('\n' + '=' * 78)
    if FAILURES:
        print(f'VERIFICATION FAILED: {len(FAILURES)} check(s)')
        for item in FAILURES:
            print('  -', item)
        return 1
    print('ALL COMMAND-LEVEL CHECKS PASSED')
    print(f'state retained at: {state_root}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
