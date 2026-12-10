from ..instrument.service import checked_int, symbol
from .ledger import accepted, get, ledger
from .contracts import Order, Return


def parse_return(number, raw):
    keys = ['return', 'mount', 'clock', 'source', 'inspector', 'rack', 'camera']
    if not isinstance(raw, dict) or set(raw) != {*keys, 'epoch', 'sequence'}:
        raise ValueError('return fields do not match certificate schema')
    values = [symbol(raw[key], key) for key in keys]
    ticket, mount, clock, source, inspector, rack, camera = values
    epoch = checked_int(raw, 'epoch', 0, 10000)
    sequence = checked_int(raw, 'sequence', 0, 10**10)
    return Return(ticket, number, mount, clock, epoch, source, inspector, sequence, rack, camera)


class Workshop:
    def __init__(self, path):
        self.path = path

    def open(self, permit, sequence):
        if permit.reservation is None or permit.position is None:
            raise ValueError('opening needs a reserved appointment')
        seq = checked_int({'sequence': sequence}, 'sequence', 0, 10**10)
        values = permit.reservation, permit.service_kit, permit.rack, permit.camera, seq, permit.position
        with ledger(self.path, write=True) as conn:
            conn.execute('INSERT OR IGNORE INTO work(number,kit,rack,camera,sequence,reserved_mount) VALUES (?,?,?,?,?,?)', values)
            item = get(conn, permit.reservation)
            if tuple(item)[:6] != values:
                raise ValueError('work order already has different booking scope')
            return Order(*item)

    def file(self, number, raw):
        note = parse_return(number, raw)
        with ledger(self.path, write=True) as conn:
            task = Order(*get(conn, number))
            if (note.rack, note.camera, note.sequence) != (task.rack, task.camera, task.sequence):
                raise ValueError('returned evidence belongs to a different camera sample')
            prior = accepted(conn, number)
            if prior is not None:
                if Return(*prior) != note:
                    raise ValueError('work order already closed with different evidence')
            else:
                values = tuple(getattr(note, field) for field in note.__dataclass_fields__)
                if conn.execute('SELECT 1 FROM returns WHERE id=?', (note.id,)).fetchone():
                    raise ValueError('return id already filed')
                conn.execute('INSERT INTO returns VALUES (?,?,?,?,?,?,?,?,?,?)', values)
                conn.execute("UPDATE work SET status='closed' WHERE number=?", (number,))
            return note

    def show(self, number):
        with ledger(self.path) as conn:
            status = Order(*get(conn, number)).describe()
            returned = accepted(conn, number)
            return {**status, 'certificate': None if returned is None else Return(*returned).describe()}

    def outstanding(self):
        with ledger(self.path) as conn:
            return [Order(*row).describe() for row in conn.execute("SELECT * FROM work WHERE status='open' ORDER BY number")]
