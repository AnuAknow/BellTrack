from __future__ import annotations

from dataclasses import dataclass

from app.models.enums import CartPurpose, CartStatus, TakenBy


@dataclass(frozen=True, slots=True)
class Cart:
    id: int
    cart_number: str
    status: CartStatus
    current_floor: str | None
    room_number: str | None
    purpose: CartPurpose | None
    guest_name: str | None
    guest_email: str | None
    guest_phone: str | None
    taken_by: TakenBy | None
    assigned_employee_id: int | None
    destination: str | None
    started_at: str | None
    updated_at: str
