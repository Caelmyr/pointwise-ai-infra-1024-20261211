from dataclasses import replace

from aislecheck.instrument.service import collect
from aislecheck.pairing.service import all_racks, eligibility, issues, matched_epochs, measure_lag, scan_rack, split_cameras
from lamp import Station


class TestPairing(Station):
    def test_pairs_hold_explicit_phases(self):
        match = scan_rack(self.plain, 'aisle')
        self.assertEqual([item.sequence for item in match.pairs], [7, 8])
        self.assertEqual([item.delta for item in match.pairs], [12, 12])
        self.assertEqual(match.unmatched, ())
        self.assertEqual(match.pairs[0].record()['before'], 100)
        self.assertEqual(match.pairs[0].record()['after'], 112)

    def test_missing_phase_is_reported(self):
        subset = collect(item for item in self.plain.readings if item.phase == 'before')
        report = scan_rack(subset, 'aisle')
        self.assertEqual(report.pairs, ())
        self.assertEqual([reason.reason for reason in report.unmatched], ['unobserved-phase', 'unobserved-phase'])
        self.assertEqual(issues(report)['unobserved'], 2)
        self.assertEqual(split_cameras(report)['eye']['unpaired'], [7, 8])

    def test_clock_reset_marks_ambiguous_sequence_when_samples_duplicate(self):
        match = scan_rack(self.moved, 'aisle', 'chart')
        self.assertEqual(match.pairs, ())
        duplicate, = match.unmatched
        self.assertEqual(duplicate.reason, 'sequence-collision')
        self.assertEqual(len(duplicate.captures), 3)
        self.assertEqual(issues(match)['ambiguous'], 1)
        self.assertEqual([item[2] for item in duplicate.captures], [1, 2, 3])

    def test_physical_repeats_do_not_include_moved_mount(self):
        clean = eligibility(scan_rack(self.plain, 'aisle'), 'old')
        self.assertEqual([entry['sequence'] for entry in clean['physical_repeats']], [7, 8])
        moved = scan_rack(self.moved, 'aisle')
        self.assertEqual(eligibility(moved, 'old')['physical_repeats'], [])
        self.assertEqual(issues(moved)['moves'], [
            {'rack': 'aisle', 'camera': 'eye', 'from': 'old', 'to': 'active', 'sequences': [7]},
        ])

    def test_raw_lag_rejects_arithmetic_between_clock_eras(self):
        clean = measure_lag(scan_rack(self.plain, 'aisle'))
        self.assertEqual([row['raw_tick_delta'] for row in clean], [50, 50])
        self.assertEqual(measure_lag(scan_rack(self.moved, 'aisle')), [])
        self.assertEqual(matched_epochs(scan_rack(self.moved, 'aisle')), [{'before': 1, 'after': 2, 'pairs': 1}])

    def test_camera_address_is_an_independent_pair_key(self):
        footage = collect([*self.plain.readings, *(replace(row, camera='side', source=row.source+'-side') for row in self.plain.readings)])
        by_rack = all_racks(footage, 'model')
        self.assertEqual(len(by_rack['aisle']['pairs']), 4)
        grouped = split_cameras(scan_rack(footage, 'aisle'))
        self.assertEqual(grouped['eye'], grouped['side'])
        self.assertEqual(grouped['side']['paired'], [7, 8])
