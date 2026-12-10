from ..instrument.service import symbol
from .appointments import current, locks, release
from .contracts import MountChange, Permit


def view(row):
    return Permit(row['kit'], row['rack'], row['camera'], row['position'], row['reservation'])


class Access:
    def __init__(self, path):
        self.path = path

    def add(self, kit, rack, camera, previous, active):
        fields = tuple(symbol(value, key) for key, value in zip(
            ('kit', 'rack', 'camera', 'previous', 'active'), (kit, rack, camera, previous, active), strict=True))
        with locks(self.path, update=True) as db:
            db.execute('INSERT OR IGNORE INTO visits VALUES (?, ?, ?, ?, ?)', fields)
            row = current(db, kit)
            if fields != tuple(row)[:5]:
                raise ValueError('service kit already assigned different access')
            return MountChange(rack, camera, previous, active, kit)

    def reserve(self, kit, position, reservation):
        symbol(reservation, 'reservation')
        with locks(self.path, update=True) as db:
            prior = current(db, kit)
            if position not in (prior['previous'], prior['active']):
                raise ValueError('mount outside service appointment')
            if prior['reservation'] is not None and (position, reservation) != (prior['position'], prior['reservation']):
                raise ValueError('kit seal already committed to an appointment')
            release(db, kit, position, reservation)
            return view(current(db, kit))

    def permit(self, kit):
        with locks(self.path) as db:
            return view(current(db, kit))

    def operations(self, rack):
        with locks(self.path) as db:
            rows = db.execute('SELECT kit FROM visits WHERE rack=? ORDER BY kit', (rack,))
            return [view(current(db, row['kit'])).describe() for row in rows]

    def planned(self, kit):
        with locks(self.path) as db:
            row = current(db, kit)
            state = view(row)
            for mount in sorted({row['previous'], row['active']}):
                yield {
                    'kit': kit,
                    'mount': mount,
                    'previous': mount == row['previous'],
                    'active': mount == row['active'],
                    'bookable': state.reservation is None or state.position == mount,
                }

    def history(self, camera):
        with locks(self.path) as db:
            cursor = db.execute('SELECT kit FROM visits WHERE camera=? ORDER BY rowid DESC', (camera,))
            return [view(current(db, row['kit'])).describe() for row in cursor]

    def booked_for(self, reservation):
        with locks(self.path) as db:
            key = db.execute('SELECT kit FROM mount_reservations WHERE reservation=?', (reservation,)).fetchone()
            if key is None:
                raise ValueError('unknown access reservation')
            return view(current(db, key['kit']))

    def room(self, rack):
        operations = self.operations(rack)
        return {'rack': rack, 'committed': sum(not row['available'] for row in operations),
                'available': sum(row['available'] for row in operations)}

    def detail(self, kit):
        with locks(self.path) as db:
            row = current(db, kit)
            return {'change': MountChange(row['rack'], row['camera'], row['previous'], row['active'], kit).describe(),
                    'permit': view(row).describe()}
