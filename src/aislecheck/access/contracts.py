from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class MountChange:
    rack: str
    camera: str
    previous: str
    active: str
    service_kit: str

    def describe(self):
        return {
            'rack': self.rack,
            'camera': self.camera,
            'previous': self.previous,
            'active': self.active,
            'service_kit': self.service_kit,
        }


@dataclass(frozen=True, slots=True)
class Permit:
    service_kit: str
    rack: str
    camera: str
    position: str | None
    reservation: str | None

    def describe(self):
        return {
            'kit': self.service_kit,
            'rack': self.rack,
            'camera': self.camera,
            'reserved_mount': self.position,
            'reservation': self.reservation,
            'available': self.reservation is None,
        }