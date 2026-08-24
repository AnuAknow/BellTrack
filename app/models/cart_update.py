from dataclasses import dataclass

from app.models.enums import CartPurpose, CartStatus, TakenBy


@dataclass(frozen=True, slots=True)
class CartUpdate:
    cart_id: int
    actor_employee_id: int
    status: CartStatus
    current_floor: str | None = None
    room_number: str | None = None
    purpose: CartPurpose | None = None
    guest_name: str | None = None
    guest_email: str | None = None
    guest_phone: str | None = None
    taken_by: TakenBy | None = None
    assigned_employee_id: int | None = None
    destination: str | None = None
    notes: str | None = None
