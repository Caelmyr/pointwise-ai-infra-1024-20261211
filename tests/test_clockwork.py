from dataclasses import replace
from pathlib import Path
import json
from aislecheck.clockwork.service import align, audit, coverage, differences, digest, load, shared_interval, times_on_clock
from aislecheck.clockwork.table import parse
from lamp import CLOCKS, Station


class TestClockwork(Station):
    def setUp(self):
        super().setUp()
        self.clockmap = load(CLOCKS)

    def test_epoch(self):
        observed = [align(self.clockmap, record) for record in self.moved.readings if record.clock == 'camclock']
        self.assertEqual([r.unified_time for r in observed], [100, 1100])
        self.assertEqual([r.reading.tick for r in observed], [100, 100])
        self.assertEqual(observed[0].calibration, 'store-cal')
        self.assertEqual(observed[1].document()['unified_time'], 1100)

    def test_existing_clock_cannot_apply_to_an_unknown_epoch(self):
        datum = replace(self.moved.readings[0], epoch=9)
        result = audit(self.clockmap, [datum, self.moved.readings[1]])
        self.assertEqual(len(result['normalized']), 1)
        self.assertIn('/9', result['unavailable'][0]['reason'])
        with self.assertRaisesRegex(ValueError, 'no calibration'):
            align(self.clockmap, datum)

    def test_anchor_bounds_are_inclusive(self):
        datum = self.moved.readings[0]
        anchor = self.clockmap.anchors[datum.clock, datum.epoch]
        self.assertEqual(align(self.clockmap, replace(datum, tick=anchor.minimum_tick)).unified_time, anchor.offset)
        self.assertEqual(align(self.clockmap, replace(datum, tick=anchor.maximum_tick)).unified_time, anchor.maximum_tick+anchor.offset)
        with self.assertRaisesRegex(ValueError, 'outside'):
            align(self.clockmap, replace(datum, tick=anchor.maximum_tick+1))

    def test_anchor_digest_is_order_independent(self):
        raw = self.clockmap.document()
        original = digest(self.clockmap)
        raw['anchors'].reverse()
        swapped = parse(raw)
        self.assertEqual(digest(swapped), original)
        raw['anchors'][0]['offset'] += 1
        revision = parse(raw)
        self.assertNotEqual(digest(revision), original)
        self.assertEqual(differences(self.clockmap, revision), [{'clock': raw['anchors'][0]['clock'], 'epoch': raw['anchors'][0]['epoch']}])

    def test_unmapped_and_out_of_range_are_separate(self):
        item = self.moved.readings[0]
        profiles = coverage(self.clockmap, [item, replace(item, tick=99999), replace(item, epoch=9)])
        self.assertEqual(profiles[0]['inside'], 1)
        self.assertEqual(profiles[0]['outside'], 1)
        self.assertEqual(profiles[0]['unmapped'], 0)
        self.assertEqual(profiles[1]['unmapped'], 1)

    def test_intersection_bounds(self):
        pair = [('camclock', 2), ('cardclock', 2)]
        self.assertEqual(shared_interval(self.clockmap, pair), {'start': 1000, 'end': 1996, 'overlap': True})
        missed = shared_interval(self.clockmap, [('camclock', 1), ('cardclock', 3)])
        self.assertEqual(missed, {'start': None, 'end': None, 'overlap': False})
        self.assertEqual([item['epoch'] for item in times_on_clock(self.clockmap, 'cardclock')], [1, 2, 3])

    def test_second_anchor_for_epoch_is_invalid(self):
        payload = self.clockmap.document()
        payload['anchors'].append(payload['anchors'][0])
        with self.assertRaisesRegex(ValueError, 'ambiguous clock epoch'):
            parse(payload)
