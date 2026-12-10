from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json

from aislecheck.__main__ import main, run_demo
from aislecheck.commands import Desk
from aislecheck.readers import respond
from lamp import CLOCKS, MOVE, OLD, SAME, Station


class TestCommands(Station):
    def invoke(self, *args):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(['--state', str(self.home), *map(str, args)])
        return code, json.loads((out if code == 0 else err).getvalue())

    def test_demo(self):
        result = run_demo()
        assert result['order']['status'] == 'closed'
        assert result['certificate']['mount'] == 'old'

    def test_real_cli_and_restart(self):
        code, report = self.invoke('paired', MOVE, 'aisle', '--threshold', '5')
        assert code == 0
        assert report['cameras'][0]['model']['mean_delta'] == '12'
        code, review = self.invoke('review', MOVE, 'aisle')
        assert review['model_gaps'] == []
        self.invoke('kit', 'move', 'aisle', 'eye', 'old', 'active')
        self.invoke('reserve', 'move', 'old', 'work-move')
        self.invoke('open', 'move', 7)
        code, done = self.invoke('return', 'work-move', OLD)
        assert done['mount'] == 'old'
        code, order = self.invoke('order', 'work-move')
        assert order['status'] == 'closed'
        assert self.invoke('permit', 'move')[1]['reserved_mount'] == 'old'

    def test_clocks_and_routes(self):
        code, normalized = self.invoke('clocks', MOVE, CLOCKS)
        assert code == 0
        assert len(normalized['normalized']) == 5
        assert self.invoke('alignment', MOVE, CLOCKS)[1]['coverage'][0]['inside'] >= 1
        assert respond(self.desk, '/healthz')[0] == 200
        assert '/order' in respond(self.desk, '/routes')[1]['reading']
        assert respond(self.desk, '/order?order=missing')[0] == 422
        assert respond(self.desk, '/unknown')[0] == 404

    def test_independent_source_and_access_operations(self):
        assert self.invoke('scope', MOVE, 'aisle', 'active')[1]['survey']['readings'] == 2
        assert self.invoke('sequence-audit', MOVE, 'aisle', 'chart')[1]['cameras']['eye']['unpaired'] == [7]
        self.invoke('kit', 'old-kit', 'aisle', 'eye', 'old', 'active')
        assert self.invoke('access-plan', 'old-kit')[1]['positions'][0]['bookable']
        assert self.invoke('availability', 'aisle')[1]['available'] == 1
