from dataclasses import dataclass

from app.models.enums import CartPurpose, CartStatus


@dataclass(frozen=True, slots=True)
class CartEvent:
    id: int
    cart_id: int
    employee_id: int | None
    action: str
    previous_status: CartStatus | None
    new_status: CartStatus | None
    floor: str | None
    room_number: str | None
    purpose: CartPurpose | None
    notes: str | None
    created_at: str
