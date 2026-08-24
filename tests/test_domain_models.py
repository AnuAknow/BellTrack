from dataclasses import FrozenInstanceError

import pytest

from app.models import (
    BellTrackError,
    Cart,
    CartEvent,
    CartNotFound,
    CartPurpose,
    CartStatus,
    Employee,
    EmployeeLimitReached,
    EmployeeNotFound,
    InvalidQRPayload,
    InvalidRoomNumber,
    InvalidStateTransition,
    NotificationEvent,
    NotificationType,
    RetrievalConflict,
    RetrievalStatus,
    RetrievalTask,
    TakenBy,
    UnauthorizedOperation,
)


def test_domain_enums_have_exact_supported_values() -> None:
    assert {item.value for item in CartStatus} == {
        "available",
        "assigned",
        "check_in",
        "check_out",
        "event",
        "storage",
        "in_use",
        "retrieval_needed",
        "returning",
        "maintenance",
        "missing",
    }
    assert {item.value for item in CartPurpose} == {
        "check_in",
        "check_out",
        "event",
        "storage",
    }
    assert {item.value for item in TakenBy} == {
        "guest",
        "front_desk",
        "valet",
        "bell_attendant",
        "shift_manager",
    }
    assert {item.value for item in RetrievalStatus} == {
        "open",
        "assigned",
        "returning",
        "completed",
        "cancelled",
    }
    assert {item.value for item in NotificationType} == {
        "checkout_cart_offer",
        "cart_retrieval_request",
        "checkout_reminder",
    }


def test_unsupported_enum_value_is_rejected() -> None:
    with pytest.raises(ValueError):
        CartStatus("unknown")


def test_domain_models_use_enum_fields_and_are_immutable() -> None:
    employee = Employee(
        1,
        "Alex",
        "bell_attendant",
        "staff",
        "pin-hash",
        True,
        "2026-08-23 10:00:00",
    )
    cart = Cart(
        1,
        "Cart 01",
        CartStatus.IN_USE,
        "3",
        "312",
        CartPurpose.CHECK_IN,
        "Guest",
        "guest@example.com",
        "555-0100",
        TakenBy.BELL_ATTENDANT,
        employee.id,
        "Lobby",
        "2026-08-23 10:00:00",
        "2026-08-23 10:01:00",
    )
    cart_event = CartEvent(
        1,
        cart.id,
        employee.id,
        "assigned",
        CartStatus.AVAILABLE,
        CartStatus.ASSIGNED,
        "3",
        "312",
        CartPurpose.CHECK_IN,
        None,
        "2026-08-23 10:01:00",
    )
    retrieval = RetrievalTask(
        1,
        cart.id,
        "3",
        "312",
        "Guest",
        "555-0100",
        "Checkout",
        RetrievalStatus.OPEN,
        employee.id,
        "2026-08-23 10:02:00",
        None,
    )
    notification = NotificationEvent(
        1,
        cart.id,
        NotificationType.CHECKOUT_REMINDER,
        "555-0100",
        "guest@example.com",
        "Your cart is ready.",
        "delivered",
        None,
        "2026-08-23 10:03:00",
        None,
    )

    assert cart.status is CartStatus.IN_USE
    assert cart.purpose is CartPurpose.CHECK_IN
    assert cart.taken_by is TakenBy.BELL_ATTENDANT
    assert cart_event.new_status is CartStatus.ASSIGNED
    assert retrieval.status is RetrievalStatus.OPEN
    assert notification.notification_type is NotificationType.CHECKOUT_REMINDER
    with pytest.raises(FrozenInstanceError):
        cart.status = CartStatus.MISSING  # type: ignore[misc]


@pytest.mark.parametrize(
    "exception_type",
    [
        CartNotFound,
        EmployeeNotFound,
        UnauthorizedOperation,
        InvalidStateTransition,
        InvalidRoomNumber,
        InvalidQRPayload,
        EmployeeLimitReached,
        RetrievalConflict,
    ],
)
def test_custom_exceptions_share_domain_base(exception_type: type[Exception]) -> None:
    error = exception_type("domain failure")

    assert isinstance(error, BellTrackError)
    assert str(error) == "domain failure"
