from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Order:
    number: str
    kit: str
    rack: str
    camera: str
    sequence: int
    reserved_mount: str
    status: str

    def describe(self):
        return {
            'work_order': self.number,
            'kit': self.kit,
            'rack': self.rack,
            'camera': self.camera,
            'sequence': self.sequence,
            'reserved_mount': self.reserved_mount,
            'status': self.status,
        }


@dataclass(frozen=True, slots=True)
class Return:
    id: str
    order: str
    mount: str
    clock: str
    epoch: int
    source: str
    signed_by: str
    sequence: int
    rack: str
    camera: str

    def describe(self):
        return {
            'return': self.id,
            'work_order': self.order,
            'mount': self.mount,
            'clock': self.clock,
            'epoch': self.epoch,
            'source': self.source,
            'inspector': self.signed_by,
            'sequence': self.sequence,
            'rack': self.rack,
            'camera': self.camera,
        }