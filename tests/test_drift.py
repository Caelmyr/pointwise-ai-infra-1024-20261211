from fractions import Fraction

from aislecheck.drift.service import camera_distribution, compare_clean_groups, rank_work, report, review_rack, scope_counts, split_signs, summarize
from aislecheck.instrument.service import read
from lamp import MODEL, Station


class TestDrift(Station):
    def test_spread(self):
        stable = summarize([10**18, 10**18 + 1, 10**18 + 2])
        self.assertEqual(stable.mean(), 10**18 + 1)
        self.assertEqual(stable.spread(), Fraction(1))
        self.assertEqual(summarize([7, 7]).spread(), Fraction(0))
        self.assertIsNone(summarize([7]).spread())
        self.assertIsNone(summarize([]).mean())
        self.assertEqual(summarize([]).message()['range'], [None, None])

    def test_model_and_chart_share_a_mean_without_being_same_channel(self):
        observed = report(self.plain, 'aisle', 4)
        camera, = observed['cameras']
        self.assertEqual(camera['model']['mean_delta'], '12')
        self.assertEqual(camera['chart']['mean_delta'], '12')
        self.assertEqual(camera['camera'], 'eye')
        self.assertEqual(camera['disposition'], 'open-recheck')
        self.assertEqual(scope_counts(self.plain, 'aisle'), {'chart': 2, 'model': 2})

    def test_absent_chart_is_not_zero_movement(self):
        observed = report(self.moved, 'aisle', 4)
        self.assertEqual(observed['cameras'][0]['chart']['pairs'], 0)
        self.assertIsNone(observed['cameras'][0]['chart']['mean_delta'])
        self.assertEqual(observed['integrity']['chart']['ambiguous'], 1)
        self.assertEqual(observed['integrity']['model']['moves'][0]['to'], 'active')

    def test_threshold_changes_disposition_only(self):
        escalated = report(self.plain, 'aisle', 12)
        snapshot = report(self.plain, 'aisle', 13)
        self.assertEqual(escalated['model_pairs'], snapshot['model_pairs'])
        self.assertEqual(snapshot['cameras'][0]['disposition'], 'monitor')
        self.assertEqual(escalated['cameras'][0]['disposition'], 'open-recheck')
        self.assertEqual(rank_work(self.plain, 13), [])
        self.assertEqual(len(rank_work(self.plain, 12)), 1)

    def test_distribution_and_trace_have_distinct_jobs(self):
        combined = camera_distribution(self.plain, 'aisle', 'model')
        self.assertEqual(combined['cameras']['eye']['mean_delta'], '12')
        issues = review_rack(self.moved, 'aisle')
        self.assertEqual(issues['model_epochs'], [{'before': 1, 'after': 2, 'pairs': 1}])
        self.assertEqual(issues['chart_gaps'][0]['reason'], 'sequence-collision')
        self.assertEqual(split_signs(self.plain, 'aisle', 'chart')['eye']['increase'], 2)

    def test_unchanged_legacy_report_despite_different_chart_source(self):
        changed_observation = read(MODEL)
        delta = compare_clean_groups(self.moved, changed_observation, 'aisle', 'model')
        self.assertEqual(delta['unchanged'], ['eye'])
        self.assertEqual(delta['changed'], [])
        contrast = compare_clean_groups(self.plain, changed_observation, 'aisle', 'chart')
        self.assertEqual(contrast['unchanged'], [])
        self.assertEqual(contrast['changed'], ['eye'])
