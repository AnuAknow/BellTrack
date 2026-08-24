from pathlib import Path

import pytest

from app.database import CartEventRepository, CartRepository, Database, EmployeeRepository
from app.models import (
    CartPurpose,
    CartStatus,
    CartUpdate,
    EmployeeNotFound,
    InvalidRoomNumber,
    InvalidStateTransition,
    TakenBy,
    UnauthorizedOperation,
)
from app.services import CartService


def setup_service(tmp_path: Path) -> tuple[Database, CartService, int, int]:
    database = Database(tmp_path / "belltrack.db")
    database.initialize()
    employee_id = EmployeeRepository(database).create(
        "Alex", "bell_attendant", "staff", "pin-hash"
    )
    cart = CartRepository(database).get_by_number("Cart 01")
    assert cart is not None
    return database, CartService(database), employee_id, cart.id


def test_valid_cart_update_persists_and_creates_audit_event(tmp_path: Path) -> None:
    database, service, employee_id, cart_id = setup_service(tmp_path)

    updated = service.update_cart(
        CartUpdate(
            cart_id=cart_id,
            actor_employee_id=employee_id,
            status=CartStatus.IN_USE,
            current_floor="3",
            room_number="312-A",
            purpose=CartPurpose.CHECK_IN,
            guest_name="Guest Name",
            guest_email="guest@example.com",
            guest_phone="555-0100",
            taken_by=TakenBy.BELL_ATTENDANT,
            assigned_employee_id=employee_id,
            destination="Room 312-A",
            notes="Delivered to guest",
        )
    )

    assert updated.status is CartStatus.IN_USE
    assert updated.current_floor == "3"
    assert updated.room_number == "312-A"
    assert updated.purpose is CartPurpose.CHECK_IN
    assert updated.taken_by is TakenBy.BELL_ATTENDANT
    assert updated.assigned_employee_id == employee_id

    events = CartEventRepository(database).list_for_cart(cart_id)
    assert len(events) == 1
    assert events[0].employee_id == employee_id
    assert events[0].previous_status is CartStatus.AVAILABLE
    assert events[0].new_status is CartStatus.IN_USE
    assert events[0].floor == "3"
    assert events[0].room_number == "312-A"
    assert events[0].purpose is CartPurpose.CHECK_IN
    assert events[0].notes == "Delivered to guest"


def test_invalid_room_number_is_rejected_without_changes(tmp_path: Path) -> None:
    database, service, employee_id, cart_id = setup_service(tmp_path)

    with pytest.raises(InvalidRoomNumber):
        service.update_cart(
            CartUpdate(
                cart_id=cart_id,
                actor_employee_id=employee_id,
                status=CartStatus.IN_USE,
                room_number="Room 312!",
            )
        )

    cart = CartRepository(database).get(cart_id)
    assert cart is not None and cart.status is CartStatus.AVAILABLE
    assert CartEventRepository(database).list_for_cart(cart_id) == []


def test_missing_and_inactive_employees_cannot_update(tmp_path: Path) -> None:
    database, service, employee_id, cart_id = setup_service(tmp_path)

    with pytest.raises(EmployeeNotFound):
        service.update_cart(
            CartUpdate(cart_id, 999, CartStatus.IN_USE)
        )

    EmployeeRepository(database).set_active(employee_id, False)
    with pytest.raises(UnauthorizedOperation):
        service.update_cart(
            CartUpdate(cart_id, employee_id, CartStatus.IN_USE)
        )


def test_non_enum_status_is_rejected(tmp_path: Path) -> None:
    _, service, employee_id, cart_id = setup_service(tmp_path)

    with pytest.raises(InvalidStateTransition):
        service.update_cart(
            CartUpdate(
                cart_id,
                employee_id,
                "in_use",  # type: ignore[arg-type]
            )
        )


def test_audit_failure_rolls_back_cart_update(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database, service, employee_id, cart_id = setup_service(tmp_path)

    def fail_audit(*args, **kwargs):
        raise RuntimeError("audit unavailable")

    monkeypatch.setattr(service.event_repository, "create", fail_audit)

    with pytest.raises(RuntimeError, match="audit unavailable"):
        service.update_cart(
            CartUpdate(cart_id, employee_id, CartStatus.IN_USE)
        )

    cart = CartRepository(database).get(cart_id)
    assert cart is not None and cart.status is CartStatus.AVAILABLE
    assert CartEventRepository(database).list_for_cart(cart_id) == []
