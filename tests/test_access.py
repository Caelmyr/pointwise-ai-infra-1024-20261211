from pathlib import Path
from dataclasses import replace

from aislecheck.access.service import Access
from lamp import ACTIVE, OLD, Station


class TestAccess(Station):
    def setUp(self):
        super().setUp()
        self.access = Access(self.home / 'access.sqlite')

    def test_single_kit(self):
        created = self.access.add('kit', 'aisle', 'eye', 'old', 'active')
        self.assertEqual(created.service_kit, 'kit')
        self.assertEqual(self.access.permit('kit').describe()['available'], True)
        first = self.access.reserve('kit', 'old', 'work-1')
        self.assertEqual(first.describe(), {'kit': 'kit', 'rack': 'aisle', 'camera': 'eye', 'reserved_mount': 'old', 'reservation': 'work-1', 'available': False})
        self.assertEqual(self.access.reserve('kit', 'old', 'work-1'), first)
        with self.assertRaisesRegex(ValueError, 'committed'):
            self.access.reserve('kit', 'active', 'work-2')
        self.access.add('other', 'aisle', 'eye', 'old', 'active')
        with self.assertRaisesRegex(ValueError, 'another service kit'):
            self.access.reserve('other', 'old', 'work-1')

    def test_current_and_previous_positions_are_explicit(self):
        self.access.add('kit', 'aisle', 'eye', 'old', 'active')
        plan = list(self.access.planned('kit'))
        self.assertEqual([item['mount'] for item in plan], ['active', 'old'])
        self.assertTrue(next(item for item in plan if item['mount']=='old')['previous'])
        with self.assertRaisesRegex(ValueError, 'outside service'):
            self.access.reserve('kit', 'other', 'wrong')

    def test_reopened_access_history(self):
        self.access.add('kit', 'aisle', 'eye', 'old', 'active')
        self.access.reserve('kit', 'active', 'work')
        reopened = Access(self.home / 'access.sqlite')
        self.assertEqual(reopened.booked_for('work').reservation, 'work')
        self.assertEqual(reopened.history('eye')[0]['kit'], 'kit')
        self.assertEqual(reopened.room('aisle'), {'rack': 'aisle', 'committed': 1, 'available': 0})

    def test_same_kit_cannot_change_assignment(self):
        self.access.add('kit', 'aisle', 'eye', 'old', 'active')
        with self.assertRaisesRegex(ValueError, 'different access'):
            self.access.add('kit', 'aisle', 'side', 'old', 'active')

    def test_access_ticket_contains_both_retired_and_active_positions(self):
        self.access.add('kit', 'aisle', 'eye', 'old', 'active')
        detail = self.access.detail('kit')
        self.assertEqual(detail['change']['previous'], 'old')
        self.assertEqual(detail['change']['active'], 'active')
        self.assertTrue(detail['permit']['available'])
        self.access.reserve('kit', 'old', 'visit')
        confirmed = self.access.detail('kit')
        self.assertEqual(confirmed['change'], detail['change'])
        self.assertEqual(confirmed['permit']['reservation'], 'visit')
        self.assertEqual(confirmed['permit']['reserved_mount'], 'old')
