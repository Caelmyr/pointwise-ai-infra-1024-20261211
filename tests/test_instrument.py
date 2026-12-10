from dataclasses import replace
from io import StringIO

from aislecheck.instrument.decode import records
from aislecheck.instrument.service import collect, decode, distinct_sources, export, inspect, read, reviews, select, source_history
from lamp import Station


class TestInstrument(Station):
    def test_duplicate(self):
        datum = self.plain.readings[0]
        observed = collect([datum, datum])
        self.assertEqual(observed.repeat_count, 1)
        self.assertEqual(observed.readings, (datum,))
        with self.assertRaisesRegex(ValueError, 'capture payload changed'):
            collect([datum, replace(datum, response=datum.response+1)])

    def test_strict_response_and_timestamp(self):
        row = self.plain.readings[0].document()
        self.assertEqual(decode(row), self.plain.readings[0])
        for field, bad in [('tick', -1), ('epoch', True), ('camera', 'bad@path'), ('response', 10001), ('phase', 'during')]:
            with self.subTest(field=field, value=bad), self.assertRaises(ValueError):
                decode({**row, field: bad})
        with self.assertRaisesRegex(ValueError, 'line 2'):
            list(records(StringIO('\ninvalid')))

    def test_coverage_by_hardware_position(self):
        body = inspect(self.moved)
        self.assertEqual(body['racks'], ['aisle'])
        self.assertEqual(body['readings'], 5)
        self.assertEqual(body['redelivered'], 0)
        self.assertEqual(len(body['groups']), 5)
        self.assertEqual(distinct_sources(self.moved, 'aisle'), [('chart', 'meter'), ('model', 'camera')])

    def test_clip_export_and_reopen(self):
        subset = select(self.moved, rack='aisle', mount='active')
        self.assertEqual(len(subset.readings), 2)
        self.assertTrue(all(row.mount == 'active' for row in subset.readings))
        path = self.home / 'active.jsonl'
        result = export(path, subset)
        self.assertEqual(result, {'file': 'active.jsonl', 'readings': 2})
        self.assertEqual(read(path), subset)
        with self.assertRaises(FileExistsError):
            export(path, subset)

    def test_independent_sources_are_visible_by_clock(self):
        logs = source_history(self.moved)
        self.assertEqual([item['source'] for item in logs], ['camera', 'meter'])
        self.assertEqual(logs[0]['epochs'], [1, 2])
        self.assertEqual(logs[1]['epochs'], [1, 2, 3])
        self.assertEqual(logs[1]['channels'], ['chart'])
        self.assertEqual(logs[1]['positions'], ['active', 'old'])
        self.assertEqual(logs[1]['captures'], 3)

    def test_review_rows_do_not_include_model_channel(self):
        chart = reviews(self.moved, 'aisle', 'after')
        self.assertEqual(len(chart), 2)
        self.assertEqual({item.source for item in chart}, {'meter'})
        self.assertEqual({item.mount for item in chart}, {'old', 'active'})
        self.assertEqual(reviews(self.moved, 'unknown', 'after'), ())
