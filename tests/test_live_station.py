from collections import Counter
from dataclasses import replace
import json

from aislecheck.clockwork.service import align, audit, load, region_for
from aislecheck.drift.service import focused_report, report
from aislecheck.instrument.service import collect, mount_counts, read, sequence_check
from aislecheck.pairing.service import scan_rack, select_pair
from aislecheck.readers import respond
from aislecheck.validation.service import investigate, omission_matrix
from lamp import ACTIVE, CLOCKS, MODEL, OLD, SAME, Station


class TestLiveStation(Station):
    def test_clock_and_mount_reports_preserve_original_captures(self):
        mapping = load(CLOCKS)
        statistics = mount_counts(self.moved, 'aisle')
        self.assertEqual(statistics, {'active': 2, 'old': 3})
        self.assertEqual(mount_counts(self.plain, 'aisle'), {'old': 8})
        material = sequence_check(self.moved, 'aisle', 7)
        self.assertEqual(len(material), 5)
        self.assertEqual(sequence_check(self.moved, 'aisle', 10), [])
        self.assertEqual(Counter(row['phase'] for row in material), {'before': 2, 'after': 3})
        timed = audit(mapping, self.moved.readings)
        self.assertEqual(timed['unavailable'], [])
        self.assertEqual(sorted(row['unified_time'] for row in timed['normalized']), [100, 100, 1100, 1100, 2604])
        self.assertIsNone(region_for(mapping, 'camclock', 3))
        original = region_for(mapping, 'cardclock', 2)
        self.assertEqual(original['offset'], 996)
        self.assertEqual(original['start'], 0)
        self.assertEqual(original['end'], 1000)

    def test_focused_report_for_known_camera_and_phase(self):
        diagnostic = focused_report(self.plain, 'aisle', 'eye', 9)
        self.assertEqual(diagnostic['camera']['disposition'], 'open-recheck')
        self.assertEqual(diagnostic['camera']['model']['pairs'], 2)
        self.assertEqual(diagnostic['camera']['model']['sample_variance'], '0')
        self.assertEqual(diagnostic['camera']['chart']['sample_variance'], '0')
        self.assertEqual(diagnostic['integrity']['chart']['ambiguous'], 0)
        candidates = scan_rack(self.plain, 'aisle', 'model')
        result = select_pair(candidates, 'eye', 8)
        self.assertEqual(result['before_mount'], 'old')
        self.assertEqual(result['after_mount'], 'old')
        self.assertEqual(result['delta'], 12)
        with self.assertRaisesRegex(ValueError, 'pair not available'):
            select_pair(candidates, 'eye', 12)
        with self.assertRaisesRegex(ValueError, 'not present'):
            focused_report(self.plain, 'aisle', 'different-eye', 9)

    def test_two_distinct_models_agree_in_old_stat_when_chart_has_collision(self):
        original = report(self.moved, 'aisle', 6)
        other = report(read(MODEL), 'aisle', 6)
        self.assertEqual(original, other)
        self.assertEqual(original['cameras'][0]['model']['mean_delta'], '12')
        issue = original['chart_pairs']['unmatched'][0]
        self.assertEqual(issue['reason'], 'sequence-collision')
        self.assertEqual(len(issue['captures']), 3)
        full_source = self.moved.readings
        compatible = collect(row for row in full_source if (row.clock, row.epoch) != ('cardclock', 3))
        usable = report(compatible, 'aisle', 6)
        self.assertEqual(usable['cameras'][0]['chart']['mean_delta'], '12')
        self.assertEqual(usable['chart_pairs']['unmatched'], [])
        different = collect(row for row in read(MODEL).readings if (row.clock, row.epoch) != ('cardclock', 3))
        altered = report(different, 'aisle', 6)
        self.assertEqual(altered['cameras'][0]['chart']['mean_delta'], '4')
        self.assertEqual(altered['cameras'][0]['model']['mean_delta'], '12')

    def test_two_kits_support_independent_mount_work(self):
        first = self.provision('old-kit')
        second = self.provision('new-kit')
        self.assertEqual(first['active'], second['active'])
        one = self.book('old-kit', 'old', 'verify-old')
        two = self.book('new-kit', 'active', 'verify-active')
        self.assertEqual(one['reserved_mount'], 'old')
        self.assertEqual(two['reserved_mount'], 'active')
        self.assertEqual(self.desk.availability('aisle')['available'], 0)
        self.assertEqual(self.desk.availability('aisle')['committed'], 2)
        self.assertEqual(len(self.desk.outstanding()['pending']), 2)
        old = self.desk.return_certificate('verify-old', OLD)
        self.assertEqual(old['mount'], 'old')
        self.assertEqual(old['epoch'], 1)
        remaining, = self.desk.outstanding()['pending']
        self.assertEqual(remaining['reserved_mount'], 'active')
        code, receipt = respond(self.desk, '/order?order=verify-old')
        self.assertEqual(code, 200)
        self.assertEqual(receipt['certificate'], old)
        self.assertEqual(self.desk.return_certificate('verify-active', ACTIVE)['epoch'], 2)
        self.assertEqual(self.desk.outstanding(), {'pending': []})

    def test_gate_is_still_bound_when_same_certificate_id_is_replayed(self):
        self.provision()
        opened = self.book()
        self.assertEqual(opened['sequence'], 7)
        certificate = json.loads(OLD.read_text())
        result = self.desk.orders.file('followup', certificate)
        changed = {**certificate, 'epoch': 2}
        with self.assertRaisesRegex(ValueError, 'different evidence'):
            self.desk.orders.file('followup', changed)
        self.assertEqual(self.desk.order('followup')['certificate'], result.describe())
        self.assertEqual(self.desk.keys.booked_for('followup').position, 'old')
        after = list(self.desk.keys.planned('part'))
        self.assertEqual([item['bookable'] for item in after], [False, True])

    def test_perturbation_recomputes_entire_prefix(self):
        results = investigate(25, 7)
        self.assertEqual(results['rows'], 100)
        self.assertEqual(results['camera_count'], 4)
        self.assertEqual(results['eligible_positions'], ['mount-0', 'mount-1', 'mount-2'])
        self.assertTrue(results['same_after_redelivery'])
        self.assertGreater(results['redelivered'], 0)
        matrix = omission_matrix(9, 5)
        self.assertEqual(matrix['baseline_pairs'], 9)
        for ordinal, row in enumerate(matrix['samples']):
            self.assertEqual(row['omitted'], ordinal)
            self.assertEqual(row['model_pairs'], 9)
            self.assertEqual(row['chart_pairs'], 8)
            self.assertEqual(row['chart_gaps'], 1)

    def test_access_occupancy_and_open_order_are_separate_transactions(self):
        self.provision()
        self.assertEqual(self.desk.availability('aisle'), {'rack': 'aisle', 'committed': 0, 'available': 1})
        with self.assertRaisesRegex(ValueError, 'reserved appointment'):
            self.desk.open('part', 7)
        initial = self.desk.reserve('part', 'old', 'followup')
        self.assertFalse(initial['available'])
        self.assertEqual(self.desk.outstanding()['pending'], [])
        opened = self.desk.open('part', 7)
        self.assertEqual(opened['work_order'], 'followup')
        with self.assertRaisesRegex(ValueError, 'different booking scope'):
            self.desk.open('part', 8)
        self.assertEqual(self.desk.open('part', 7), opened)
        self.assertEqual(self.desk.order('followup')['status'], 'open')

    def test_clock_upstream_audit_does_not_change_instrument_phases(self):
        from aislecheck.instrument.service import phases

        self.assertEqual(phases(self.moved, 'aisle'), {'after': 3, 'before': 2})
        self.assertEqual(phases(self.moved, 'other'), {})
        normalized = audit(load(CLOCKS), self.moved.readings)
        self.assertEqual(len(normalized['normalized']), 5)
        replayed = collect(reversed(self.moved.readings))
        self.assertEqual(phases(replayed, 'aisle'), {'after': 3, 'before': 2})
        self.assertEqual(audit(load(CLOCKS), replayed.readings), normalized)

    def test_clocks_allow_only_projected_interval_and_refuse_identifier_reuse(self):
        clocks = load(CLOCKS)
        chosen = [row for row in self.moved.readings if row.channel.value == 'chart']
        prior, current, archive = [align(clocks, row) for row in chosen]
        self.assertEqual(prior.reading.sequence, current.reading.sequence)
        self.assertEqual(current.reading.sequence, archive.reading.sequence)
        self.assertEqual(prior.unified_time, 100)
        self.assertEqual(current.unified_time, 1100)
        self.assertEqual(archive.unified_time, 2604)
        self.assertEqual(current.reading.mount, 'active')
        self.assertEqual(archive.reading.mount, 'old')
        self.assertNotEqual(current.reading.capture_id, archive.reading.capture_id)
        with self.assertRaisesRegex(ValueError, 'capture payload changed'):
            collect([current.reading, replace(current.reading, rack='another')])

    def test_open_reservation_is_scoped_to_kit_and_station(self):
        self.desk.kit('unit-one', 'aisle', 'eye', 'old', 'active')
        self.desk.kit('unit-two', 'other', 'other-eye', 'shelf', 'shelf')
        self.desk.reserve('unit-one', 'active', 'future')
        self.desk.reserve('unit-two', 'shelf', 'fixed')
        facilities = self.desk.operations('other')['permits']
        self.assertEqual(len(facilities), 1)
        self.assertEqual(facilities[0]['reservation'], 'fixed')
        self.desk.open('unit-one', 7)
        self.desk.open('unit-two', 9)
        code, active_work = respond(self.desk, '/outstanding')
        self.assertEqual(code, 200)
        self.assertEqual({row['rack'] for row in active_work['pending']}, {'aisle', 'other'})
        code, wrong = respond(self.desk, '/permit?kit=unit-one&kit=unit-two')
        self.assertEqual(code, 400)
        self.assertIn('repeated', wrong['problem'])

    def test_terminal_error_does_not_append_a_certificate(self):
        from aislecheck.__main__ import main
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO

        self.provision()
        self.book()
        wrong = self.home / 'wrong.json'
        document = json.loads(ACTIVE.read_text())
        document['camera'] = 'other'
        wrong.write_text(json.dumps(document))
        before = self.desk.order('followup')
        output = StringIO()
        with redirect_stderr(output):
            result = main(['--state', str(self.home), 'return', 'followup', str(wrong)])
        self.assertEqual(result, 2)
        self.assertIn('different camera sample', json.loads(output.getvalue())['error'])
        self.assertEqual(self.desk.order('followup'), before)
        good = StringIO()
        with redirect_stdout(good):
            status = main(['--state', str(self.home), 'return', 'followup', str(OLD)])
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(good.getvalue())['return'], 'old-card')
        self.assertEqual(self.desk.order('followup')['status'], 'closed')

    def test_untouched_workshop_remains_empty_on_diagnostic_reads(self):
        self.assertEqual(self.desk.outstanding(), {'pending': []})
        work = self.desk.recommendations(SAME, 12)
        item, = work['rechecks']
        self.assertEqual(item['camera'], 'eye')
        self.assertEqual(item['model']['mean_delta'], '12')
        self.assertEqual(item['chart']['mean_delta'], '12')
        self.assertEqual(self.desk.directions(SAME, 'aisle', 'model')['direction']['eye']['increase'], 2)
        self.assertEqual(self.desk.diff(SAME, SAME, 'aisle', 'model')['unchanged'], ['eye'])
        self.assertEqual(self.desk.outstanding(), {'pending': []})
        self.assertEqual(self.desk.availability('aisle')['available'], 0)

    def test_same_mount_ordinary_chain_can_complete_independently_of_shift_kit(self):
        self.provision('continuity', from_mount='old', to_mount='old')
        options = self.desk.access_plan('continuity')['positions']
        self.assertEqual(len(options), 1)
        self.assertTrue(options[0]['active'])
        self.assertTrue(options[0]['previous'])
        self.assertTrue(options[0]['bookable'])
        self.book('continuity', 'old', 'observed')
        self.assertEqual(self.desk.permit('continuity')['reservation'], 'observed')
        self.assertEqual(self.desk.order('observed')['status'], 'open')
        self.desk.return_certificate('observed', OLD)
        self.assertEqual(self.desk.order('observed')['status'], 'closed')
        self.assertEqual(self.desk.order('observed')['certificate']['epoch'], 1)
        self.provision('next')
        self.assertEqual(self.desk.permit('next')['reservation'], None)
        self.assertEqual(self.desk.availability('aisle')['available'], 1)
        self.assertEqual(self.desk.availability('aisle')['committed'], 1)
        self.assertEqual(self.desk.outstanding()['pending'], [])
        code, active = respond(self.desk, '/permit?kit=next')
        self.assertEqual(code, 200)
        self.assertTrue(active['available'])
        self.assertEqual(active['rack'], 'aisle')
