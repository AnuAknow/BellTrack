from dataclasses import dataclass

from app.models.enums import RetrievalStatus


@dataclass(frozen=True, slots=True)
class RetrievalTask:
    id: int
    cart_id: int
    floor: str | None
    room_number: str | None
    guest_name: str | None
    guest_phone: str | None
    reason: str | None
    status: RetrievalStatus
    assigned_employee_id: int | None
    created_at: str
    completed_at: str | None
