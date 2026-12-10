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

    def open(self, permit, sequence, *, promise=None, expected_clock=None,
             expected_epoch=None, expected_source=None):
        if permit.reservation is None or permit.position is None:
            raise ValueError('opening needs a reserved appointment')
        seq = checked_int({'sequence': sequence}, 'sequence', 0, 10**10)
        if expected_epoch is not None:
            expected_epoch = checked_int({'epoch': expected_epoch}, 'epoch', 0, 10000)
        if promise is not None:
            symbol(promise, 'promise')
        if expected_clock is not None:
            symbol(expected_clock, 'expected_clock')
        if expected_source is not None:
            symbol(expected_source, 'expected_source')
        scope = (promise, expected_clock, expected_epoch, expected_source)
        values = (
            permit.reservation, permit.service_kit, permit.rack, permit.camera, seq,
            permit.position, *scope,
        )
        with ledger(self.path, write=True) as conn:
            conn.execute(
                'INSERT OR IGNORE INTO work(number,kit,rack,camera,sequence,reserved_mount,'
                'promise,expected_clock,expected_epoch,expected_source) '
                'VALUES (?,?,?,?,?,?,?,?,?,?)',
                values,
            )
            item = get(conn, permit.reservation)
            if tuple(item)[:6] != values[:6]:
                raise ValueError('work order already has different booking scope')
            if tuple(item)[7:11] != scope:
                raise ValueError('work order already bound to different evidence scope')
            return Order(*item)

    def binding_problems(self, task, note):
        """Conditions the receiving desk must check against the original appointment."""
        problems = []
        if note.mount != task.reserved_mount:
            problems.append(
                f"position mount {note.mount!r} does not match appointment position "
                f"{task.reserved_mount!r}"
            )
        if task.expected_clock is not None:
            if (note.clock, note.epoch) != (task.expected_clock, task.expected_epoch):
                problems.append(
                    f"clock generation {note.clock}/{note.epoch} does not match appointment "
                    f"clock generation {task.expected_clock}/{task.expected_epoch}"
                )
            if task.expected_source is not None and note.source != task.expected_source:
                problems.append(
                    f"independent source {note.source!r} does not match appointed source "
                    f"{task.expected_source!r}"
                )
        return problems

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
                problems = self.binding_problems(task, note)
                if problems:
                    raise ValueError('return certificate rejected by appointment gate: ' + '; '.join(problems))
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
