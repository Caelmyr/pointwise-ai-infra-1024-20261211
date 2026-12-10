import unittest

from aislecheck.validation.scenes import alter_order, generate, missing_chart
from aislecheck.validation.service import bench, omission_matrix, offset_parity, replay, sweep_offsets, timing_scales
from aislecheck.instrument.service import collect
from aislecheck.drift.service import report


class TestValidation(unittest.TestCase):
    def test_seed(self):
        assert tuple(generate(4, 9)) == tuple(generate(4, 9))
        assert tuple(generate(4, 9)) != tuple(generate(4, 10))
        assert len({item.capture_id for item in generate(9, 9)}) == 36

    def test_omission_keeps_model_and_marks_chart(self):
        source = tuple(generate(6, 2))
        missing = missing_chart(source, 2)
        result = report(collect(missing), 'aisle', 3)
        assert len(result['model_pairs']['pairs']) == 6
        assert len(result['chart_pairs']['pairs']) == 5
        assert result['integrity']['chart']['unobserved'] == 1

    def test_replay(self):
        result = replay(12, 5, 7)
        assert result['divergent'] == 0
        assert result['attempts'] == 5
        assert result['largest_repeat_count'] >= 1

    def test_bench_and_scale(self):
        result = bench(8, 2)
        assert result['records'] == 32
        assert result['cycles'] == 2
        assert result['peak_bytes'] > 0
        assert timing_scales(4, 1, 3)['series'][-1]['expected_pairs'] == 16

    def test_offsets_preserve_pair_delta(self):
        assert offset_parity(8, 300, 9)['same']
        assert sweep_offsets(8, [-5, 0, 17], 9)['results'][1]['same']
        assert len(omission_matrix(5, 3)['samples']) == 5
