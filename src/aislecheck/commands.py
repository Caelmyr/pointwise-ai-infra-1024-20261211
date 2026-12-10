import json
from pathlib import Path

from .access.service import Access
from .clockwork.service import audit, coverage, differences, load
from .drift.service import compare_clean_groups, rank_work, report, review_rack, split_signs
from .instrument.service import export, inspect, read, select, source_history
from .pairing.service import all_racks, measure_lag, scan_rack, split_cameras
from .workshop.service import Workshop


class Desk:
    def __init__(self, state):
        work = Path(state)
        self.keys = Access(work / 'field-access.sqlite')
        self.orders = Workshop(work / 'workshop.sqlite')

    def scan(self, material):
        return inspect(read(material))

    def clocks(self, material, mapping):
        return audit(load(mapping), read(material).readings)

    def clock_diff(self, first, second):
        return {'changed_anchors': differences(load(first), load(second))}

    def paired(self, material, rack, threshold=5):
        return report(read(material), rack, threshold)

    def survey(self, material, channel):
        return all_racks(read(material), channel)

    def review(self, material, rack):
        return review_rack(read(material), rack)

    def recommendations(self, material, threshold=5):
        return {'rechecks': rank_work(read(material), threshold)}

    def kit(self, kit, rack, camera, previous, active):
        return self.keys.add(kit, rack, camera, previous, active).describe()

    def reserve(self, kit, mount, order):
        return self.keys.reserve(kit, mount, order).describe()

    def permit(self, kit):
        return self.keys.permit(kit).describe()

    def open(self, kit, sequence):
        return self.orders.open(self.keys.permit(kit), sequence).describe()

    def return_certificate(self, order, certificate):
        with Path(certificate).open(encoding='utf-8') as reader:
            return self.orders.file(order, json.load(reader)).describe()

    def order(self, order):
        return self.orders.show(order)

    def outstanding(self):
        return {'pending': self.orders.outstanding()}

    def operations(self, rack):
        return {'permits': self.keys.operations(rack)}

    def scope(self, material, rack, mount):
        chosen = select(read(material), rack=rack, mount=mount)
        return {'survey': inspect(chosen), 'sources': source_history(chosen)}

    def clip(self, material, rack, mount, output):
        return export(output, select(read(material), rack=rack, mount=mount))

    def alignment(self, material, mapping):
        return {'coverage': coverage(load(mapping), read(material).readings)}

    def sequence_audit(self, material, rack, channel):
        pairing = scan_rack(read(material), rack, channel)
        return {'cameras': split_cameras(pairing), 'trusted_raw_lag': measure_lag(pairing)}

    def directions(self, material, rack, channel):
        return {'direction': split_signs(read(material), rack, channel)}

    def diff(self, first, second, rack, channel):
        return compare_clean_groups(read(first), read(second), rack, channel)

    def access_plan(self, kit):
        return {'positions': list(self.keys.planned(kit))}

    def availability(self, rack):
        return self.keys.room(rack)
