import json
from pathlib import Path

from .access.service import Access
from .clockwork.service import audit, coverage, differences, load
from .drift.service import compare_clean_groups, rank_work, report, review_rack, split_signs
from .instrument.service import export, inspect, read, select, source_history
from .pairing.service import all_racks, measure_lag, scan_rack, split_cameras
from .recheck.service import diagnose, select_option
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

    def net_change(self, material, mapping, rack=None, camera=None, max_gap=2):
        survey = read(material)
        return diagnose(
            survey, load(mapping), rack=rack, camera=camera, max_gap=max_gap,
            material=str(material), mapping=str(mapping),
        )

    def schedule(self, material, mapping, *, kit, rack, camera, previous, active,
                 order, choice, sequence=None, max_gap=2):
        report_card = self.net_change(
            material, mapping, rack=rack, camera=camera, max_gap=max_gap,
        )
        option = select_option(report_card, choice)
        seq = option['sequence'] if sequence is None else sequence
        self.kit(kit, rack, camera, previous, active)
        self.reserve(kit, option['mount'], order)
        opened = self.orders.open(
            self.keys.permit(kit), seq,
            promise=option['promise'],
            expected_clock=option['expected_clock'],
            expected_epoch=option['expected_epoch'],
            expected_source=option['expected_source'],
        ).describe()
        return {
            'choice': choice,
            'promise': option['promise'],
            'commitment': option['commitment'],
            'appointment': opened,
            'permit': self.keys.permit(kit).describe(),
            'order': self.orders.show(order),
            'diagnosis': report_card,
        }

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

    def open(self, kit, sequence, *, promise=None, expected_clock=None,
             expected_epoch=None, expected_source=None):
        return self.orders.open(
            self.keys.permit(kit), sequence,
            promise=promise, expected_clock=expected_clock,
            expected_epoch=expected_epoch, expected_source=expected_source,
        ).describe()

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
