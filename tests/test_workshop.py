from dataclasses import replace
import json

from aislecheck.instrument.service import read
from aislecheck.workshop.service import Workshop
from lamp import ACTIVE, OLD, Station


class TestWorkshop(Station):
    def setUp(self):
        super().setUp()
        self.provision()
        self.book()
        self.work = Workshop(self.home / 'workshop.sqlite')

    def test_return_matches_reserved_position_and_sequence(self):
        certificate = self.work.file('followup', json.loads(OLD.read_text()))
        self.assertEqual(certificate.mount, 'old')
        self.assertEqual(self.work.show('followup')['status'], 'closed')
        self.assertEqual(self.work.show('followup')['certificate']['return'], 'old-card')
        self.assertEqual(self.work.outstanding(), [])

    def test_wrong_camera_or_sequence_cannot_close_order(self):
        wrong = json.loads(OLD.read_text())
        wrong['camera'] = 'different-eye'
        with self.assertRaisesRegex(ValueError, 'different camera sample'):
            self.work.file('followup', wrong)
        self.assertEqual(self.work.show('followup')['status'], 'open')
        wrong = json.loads(OLD.read_text())
        wrong['sequence'] = 8
        with self.assertRaisesRegex(ValueError, 'different camera sample'):
            self.work.file('followup', wrong)
        self.assertEqual(self.work.outstanding()[0]['status'], 'open')

    def test_replay_same_certificate_is_idempotent(self):
        document = json.loads(OLD.read_text())
        first = self.work.file('followup', document)
        second = self.work.file('followup', document)
        self.assertEqual(first, second)
        with self.assertRaisesRegex(ValueError, 'different evidence'):
            self.work.file('followup', {**document, 'source': 'new-meter'})
        self.assertEqual(self.work.show('followup')['certificate']['source'], 'meter')

    def test_return_id_cannot_move_to_another_order(self):
        self.provision('second')
        self.book('second', 'active', 'second-order', 9)
        document = json.loads(OLD.read_text())
        with self.assertRaisesRegex(ValueError, 'different camera sample'):
            self.work.file('second-order', document)
        self.work.file('followup', document)
        with self.assertRaisesRegex(ValueError, 'return id already filed'):
            self.work.file('second-order', {**document, 'sequence': 9})

    def test_reopened(self):
        self.work.file('followup', json.loads(OLD.read_text()))
        reopened = Workshop(self.home / 'workshop.sqlite')
        self.assertEqual(reopened.show('followup'), self.work.show('followup'))
        self.assertEqual(reopened.outstanding(), [])

    def test_unknown_order_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'unknown work order'):
            self.work.show('missing')
        with self.assertRaisesRegex(ValueError, 'unknown work order'):
            self.work.file('missing', json.loads(OLD.read_text()))
