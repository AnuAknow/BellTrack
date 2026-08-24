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
    first_name: str = ""
    last_name: str = ""

    @property
    def display_name(self) -> str:
        full_name = f"{self.first_name} {self.last_name}".strip()
        return full_name or self.name
