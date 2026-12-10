from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from aislecheck.commands import Desk
from aislecheck.instrument.service import read

FIXTURES = Path('fixtures')
SAME = FIXTURES / 'one-mount.jsonl'
MOVE = FIXTURES / 'moved-mount.jsonl'
MODEL = FIXTURES / 'moved-model.jsonl'
CLOCKS = FIXTURES / 'timebases.json'
OLD = FIXTURES / 'old-return.json'
ACTIVE = FIXTURES / 'active-return.json'


class Station(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.desk = Desk(self.home)
        self.plain = read(SAME)
        self.moved = read(MOVE)

    def provision(self, kit='part', from_mount='old', to_mount='active'):
        return self.desk.kit(kit, 'aisle', 'eye', from_mount, to_mount)

    def book(self, kit='part', mount='old', order='followup', seq=7):
        self.desk.reserve(kit, mount, order)
        return self.desk.open(kit, seq)
