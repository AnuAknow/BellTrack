from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from app.database import (
    CartEventRepository,
    CartRepository,
    CartNotificationQueueRepository,
    Database,
    EmployeeRepository,
    SettingsRepository,
)
from app.models import (
    Cart,
    CartNotFound,
    CartPurpose,
    CartStatus,
    CartUpdate,
    Employee,
    EmployeeNotFound,
    InvalidRoomNumber,
    InvalidStateTransition,
    TakenBy,
    UnauthorizedOperation,
)

_ROOM_NUMBER_PATTERN = re.compile(r"^[A-Za-z0-9-]{1,10}$")


class CartService:
    def __init__(self, database: Database) -> None:
        self.database = database
        self.repository = CartRepository(database)
        self.employee_repository = EmployeeRepository(database)
        self.event_repository = CartEventRepository(database)
        self.queue_repository = CartNotificationQueueRepository(database)
        self.settings_repository = SettingsRepository(database)

    def list_carts(self) -> list[Cart]:
        return self.repository.list_all()

    def get_cart(self, cart_id: int) -> Cart:
        cart = self.repository.get(cart_id)
        if cart is None:
            raise CartNotFound(f"Cart {cart_id} was not found.")
        return cart

    def list_active_employees(self) -> list[Employee]:
        return self.employee_repository.list_active()

    @staticmethod
    def _optional_text(value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    def update_cart(self, update: CartUpdate) -> Cart:
        cart = self.get_cart(update.cart_id)
        actor = self.employee_repository.get(update.actor_employee_id)
        if actor is None:
            raise EmployeeNotFound(
                f"Employee {update.actor_employee_id} was not found."
            )
        if not actor.active or actor.access_level not in {"staff", "manager"}:
            raise UnauthorizedOperation("An active staff member is required.")

        if not isinstance(update.status, CartStatus):
            raise InvalidStateTransition("Select a supported cart status.")
        if update.purpose is not None and not isinstance(update.purpose, CartPurpose):
            raise ValueError("Select a supported cart purpose.")
        if update.taken_by is not None and not isinstance(update.taken_by, TakenBy):
            raise ValueError("Select a supported taken-by value.")

        room_number = self._optional_text(update.room_number)
        if room_number is not None and not _ROOM_NUMBER_PATTERN.fullmatch(room_number):
            raise InvalidRoomNumber(
                "Room number must contain 1-10 letters, numbers, or hyphens."
            )

        if update.assigned_employee_id is not None:
            assigned_employee = self.employee_repository.get(
                update.assigned_employee_id
            )
            if assigned_employee is None or not assigned_employee.active:
                raise EmployeeNotFound("Select an active assigned employee.")

        current_floor = self._optional_text(update.current_floor)
        guest_name = self._optional_text(update.guest_name)
        guest_email = self._optional_text(update.guest_email)
        guest_phone = self._optional_text(update.guest_phone)
        destination = self._optional_text(update.destination)
        notes = self._optional_text(update.notes)

        entering_assigned = (
            cart.status is not CartStatus.ASSIGNED
            and update.status is CartStatus.ASSIGNED
        )
        interval = (
            self.settings_repository.get().notification_interval_minutes
            if entering_assigned
            else None
        )
        with self.database.transaction() as connection:
            self.repository.update(
                cart.id,
                status=update.status,
                current_floor=current_floor,
                room_number=room_number,
                purpose=update.purpose,
                guest_name=guest_name,
                guest_email=guest_email,
                guest_phone=guest_phone,
                taken_by=update.taken_by,
                assigned_employee_id=update.assigned_employee_id,
                destination=destination,
                connection=connection,
            )
            self.event_repository.create(
                cart.id,
                "manual_update",
                actor.id,
                previous_status=cart.status,
                new_status=update.status,
                floor=current_floor,
                room_number=room_number,
                purpose=update.purpose,
                notes=notes,
                connection=connection,
            )
            if entering_assigned:
                assert interval is not None
                queued_at = datetime.now(timezone.utc).replace(microsecond=0)
                due_at = queued_at + timedelta(minutes=interval)
                self.queue_repository.enqueue(
                    cart.id,
                    queued_at.strftime("%Y-%m-%d %H:%M:%S"),
                    due_at.strftime("%Y-%m-%d %H:%M:%S"),
                    interval,
                    connection=connection,
                )
            elif update.status is not CartStatus.ASSIGNED:
                self.queue_repository.remove(cart.id, connection=connection)

        return self.get_cart(cart.id)

    def process_expired_assignments(self, now: datetime | None = None) -> list[int]:
        effective_now = now or datetime.now(timezone.utc)
        timestamp = effective_now.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        with self.database.transaction() as connection:
            cart_ids = self.queue_repository.list_due_cart_ids(
                timestamp, connection=connection
            )
            for cart_id in cart_ids:
                self.repository.update_status(
                    cart_id, CartStatus.RETRIEVAL_NEEDED, connection=connection
                )
                self.event_repository.create(
                    cart_id,
                    "retrieval_interval_expired",
                    previous_status=CartStatus.ASSIGNED,
                    new_status=CartStatus.RETRIEVAL_NEEDED,
                    notes="Configured assignment interval expired.",
                    connection=connection,
                )
                self.queue_repository.remove(cart_id, connection=connection)
        return cart_ids
