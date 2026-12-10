import json
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO

from aislecheck.__main__ import main
from aislecheck.commands import Desk
from aislecheck.clockwork.service import load
from aislecheck.instrument.decode import decode
from aislecheck.instrument.service import collect
from aislecheck.recheck.pairs import clock_pair
from lamp import ACTIVE, CLOCKS, MOVE, MODEL, OLD, Station


class TestShiftRecheck(Station):
    def invoke(self, *args):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(['--state', str(self.home), *map(str, args)])
        payload = out.getvalue() if code == 0 else err.getvalue()
        return code, json.loads(payload)

    def test_two_samples_give_verifiably_different_net_changes(self):
        mount = self.desk.net_change(MOVE, CLOCKS, rack='aisle')
        model = self.desk.net_change(MODEL, CLOCKS, rack='aisle')

        self.assertEqual(mount['pair_count'], 2)
        self.assertEqual(model['pair_count'], 2)
        # The model channel move is identical in both inputs (+12).
        self.assertEqual(mount['net']['model_change_exact'], '12')
        self.assertEqual(model['net']['model_change_exact'], '12')
        # The independent card leg differs once the wrong-era card is excluded.
        self.assertEqual(mount['net']['chart_change_exact'], '12')
        self.assertEqual(model['net']['chart_change_exact'], '4')
        self.assertEqual(mount['net']['net_residual_change_exact'], '0')
        self.assertEqual(model['net']['net_residual_change_exact'], '8')

        for report in (mount, model):
            wrong = report['wrong_generation_cards']
            self.assertEqual(len(wrong), 1)
            capture = wrong[0]['captures'][0]
            self.assertEqual(
                (capture['clock'], capture['epoch'], capture['unified_time']),
                ('cardclock', 3, 2604),
            )
            self.assertEqual(wrong[0]['classification'], 'wrong-generation-old-card')
            self.assertEqual(report['unattributed_capture_count'], 1)
            self.assertEqual(report['comparable_reading_count'], 4)

        options = {item['choice']: item for item in mount['options']}
        self.assertEqual(
            (options['historical']['mount'], options['historical']['expected_clock'],
             options['historical']['expected_epoch'], options['historical']['expected_source'],
             options['historical']['sequence']),
            ('old', 'cardclock', 1, 'meter', 7),
        )
        self.assertEqual(
            (options['active']['mount'], options['active']['expected_clock'],
             options['active']['expected_epoch'], options['active']['expected_source'],
             options['active']['sequence']),
            ('active', 'cardclock', 2, 'meter', 7),
        )

    def test_net_change_cli(self):
        code, report = self.invoke('net-change', MOVE, CLOCKS, '--rack', 'aisle')
        self.assertEqual(code, 0)
        self.assertEqual(report['net']['net_residual_change_exact'], '0')
        code, report = self.invoke('net-change', MODEL, CLOCKS, '--rack', 'aisle', '--max-gap', '2')
        self.assertEqual(code, 0)
        self.assertEqual(report['net']['net_residual_change_exact'], '8')

    def test_engine_keeps_undecidable_states(self):
        clocks = load(CLOCKS)

        def reading(**overrides):
            raw = {
                'rack': 'aisle', 'camera': 'eye', 'mount': 'old', 'phase': 'before',
                'channel': 'model', 'source': 'camera', 'clock': 'camclock', 'epoch': 1,
                'tick': 100, 'sequence': 7, 'response': 100,
            }
            raw.update(overrides)
            return decode(raw)

        def card(**overrides):
            raw = {
                'rack': 'aisle', 'camera': 'eye', 'mount': 'old', 'phase': 'before',
                'channel': 'chart', 'source': 'meter', 'clock': 'cardclock', 'epoch': 1,
                'tick': 100, 'sequence': 7, 'response': 100,
            }
            raw.update(overrides)
            return decode(raw)

        # The shared timebase projects cardclock/1 tick t to t-5 while camclock/1 is identity.
        # Two unique candidates inside the window -> multiple solutions -> undecidable.
        pairs, issues, _ = clock_pair(
            collect([reading(), card(tick=105), card(tick=107)]).readings, clocks,
        )
        self.assertEqual(pairs, ())
        self.assertEqual([i.reason for i in issues], ['multiple-candidates'])

        # No calibrated anchor for the card generation -> clock evidence insufficient.
        pairs, issues, _ = clock_pair(
            collect([reading(), card(epoch=9)]).readings, clocks,
        )
        self.assertEqual(pairs, ())
        self.assertEqual(issues[0].reason, 'clock-evidence-insufficient')

        # Candidate farther than two unified units -> no correspondence.
        pairs, issues, _ = clock_pair(
            collect([reading(tick=100), card(tick=110)]).readings, clocks,
        )
        self.assertEqual(pairs, ())
        self.assertEqual(issues[0].reason, 'candidate-outside-time-window')

        # A card from the same source as the model is not an independent source.
        pairs, issues, _ = clock_pair(
            collect([reading(source='meter'), card(source='meter', tick=105)]).readings, clocks,
        )
        self.assertEqual(pairs, ())
        self.assertEqual(issues[0].reason, 'no-independent-source-card')

        # Exactly one candidate within the window pairs (card tick 104 -> unified 99).
        pairs, issues, _ = clock_pair(
            collect([reading(tick=100), card(tick=104, response=104)]).readings, clocks,
        )
        self.assertEqual(issues, ())
        self.assertEqual(len(pairs), 1)
        self.assertEqual((pairs[0].gap, pairs[0].residual), (1, -4))

    def test_cli_restart_cross_position_then_actual_certificate(self):
        # Diagnosis-driven explicit appointment for the old-position promise.
        code, scheduled = self.invoke(
            'schedule', MOVE, CLOCKS, '--kit', 'shift', '--order', 'recheck-one',
            '--choice', 'historical',
        )
        self.assertEqual(code, 0)
        self.assertEqual(scheduled['promise'], 'historical-comparability')
        self.assertEqual(scheduled['appointment']['reserved_mount'], 'old')
        self.assertEqual(scheduled['appointment']['appointment_epoch'], 1)

        # New process equivalents keep reading the same SQLite work order.
        code, error = self.invoke('return', 'recheck-one', ACTIVE)
        self.assertEqual(code, 2)
        self.assertIn('appointment gate', error['error'])
        self.assertIn("position mount 'active' does not match appointment position 'old'",
                      error['error'])
        self.assertIn('clock generation cardclock/2 does not match appointment clock generation cardclock/1',
                      error['error'])

        code, order = self.invoke('order', 'recheck-one')
        self.assertEqual(code, 0)
        self.assertEqual(order['status'], 'open')
        self.assertIsNone(order['certificate'])

        # A freshly reopened Desk sees the same unclosed order on disk.
        reopened = Desk(self.home)
        self.assertEqual(reopened.order('recheck-one')['status'], 'open')
        self.assertEqual(reopened.outstanding()['pending'][0]['work_order'], 'recheck-one')

        # The actual appointment position's certificate closes and is re-readable.
        code, receipt = self.invoke('return', 'recheck-one', OLD)
        self.assertEqual(code, 0)
        self.assertEqual(receipt['return'], 'old-card')
        code, closed = self.invoke('order', 'recheck-one')
        self.assertEqual(code, 0)
        self.assertEqual(closed['status'], 'closed')
        self.assertEqual(closed['promise'], 'historical-comparability')
        self.assertEqual(closed['certificate']['return'], 'old-card')
        self.assertEqual((closed['certificate']['mount'], closed['certificate']['epoch']),
                         ('old', 1))
        code, reread = self.invoke('order', 'recheck-one')
        self.assertEqual(code, 0)
        self.assertEqual(reread, closed)

        # The one seal cannot complete the other position under a second order.
        code, error = self.invoke('reserve', 'shift', 'active', 'second-order')
        self.assertEqual(code, 2)
        self.assertIn('committed', error['error'])
        self.assertEqual(self.desk.outstanding(), {'pending': []})

    def test_active_choice_gate_runs_in_the_other_direction(self):
        result = self.desk.schedule(
            str(MODEL), str(CLOCKS), kit='shift-active', rack='aisle', camera='eye',
            previous='old', active='active', order='cert-active', choice='active',
        )
        self.assertEqual(result['promise'], 'active-certification')
        self.assertEqual(result['appointment']['reserved_mount'], 'active')
        self.assertEqual(result['diagnosis']['net']['net_residual_change_exact'], '8')

        with self.assertRaisesRegex(ValueError, 'appointment gate'):
            self.desk.return_certificate('cert-active', str(OLD))
        order = self.desk.order('cert-active')
        self.assertEqual(order['status'], 'open')
        self.assertIsNone(order['certificate'])

        receipt = self.desk.return_certificate('cert-active', str(ACTIVE))
        self.assertEqual(receipt['return'], 'active-card')
        closed = self.desk.order('cert-active')
        self.assertEqual(closed['status'], 'closed')
        self.assertEqual(closed['certificate']['mount'], 'active')
        self.assertEqual(closed['certificate']['epoch'], 2)

    def test_each_appointment_binding_condition_is_checked(self):
        self.desk.schedule(
            str(MOVE), str(CLOCKS), kit='bound', rack='aisle', camera='eye',
            previous='old', active='active', order='bound-order', choice='historical',
        )
        source_mut = self.home / 'source.json'
        document = json.loads(OLD.read_text())
        document['source'] = 'lab-meter'
        source_mut.write_text(json.dumps(document))
        with self.assertRaisesRegex(ValueError, 'independent source'):
            self.desk.return_certificate('bound-order', str(source_mut))

        epoch_mut = self.home / 'epoch.json'
        document = json.loads(OLD.read_text())
        document['epoch'] = 3
        epoch_mut.write_text(json.dumps(document))
        with self.assertRaisesRegex(ValueError, 'clock generation cardclock/3'):
            self.desk.return_certificate('bound-order', str(epoch_mut))

        # The ready other-position certificate trips position + clock generation.
        with self.assertRaisesRegex(ValueError, 'position mount'):
            self.desk.return_certificate('bound-order', str(ACTIVE))

        self.assertEqual(self.desk.order('bound-order')['status'], 'open')
        receipt = self.desk.return_certificate('bound-order', str(OLD))
        self.assertEqual(receipt['return'], 'old-card')
        self.assertEqual(self.desk.order('bound-order')['status'], 'closed')

    def test_unknown_choice_is_refused_before_booking(self):
        with self.assertRaisesRegex(ValueError, "choice must be one of"):
            self.desk.schedule(
                str(MOVE), str(CLOCKS), kit='k', rack='aisle', camera='eye',
                previous='old', active='active', order='o', choice='nonexistent',
            )
        self.assertEqual(self.desk.outstanding(), {'pending': []})
