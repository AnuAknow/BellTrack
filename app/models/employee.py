from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Employee:
    id: int
    name: str
    role: str
    access_level: str
    pin_hash: str
    active: bool
    created_at: str
