from contextlib import closing
from pathlib import Path

import pytest

from app.database import (
    CartEventRepository,
    CartRepository,
    Database,
    EmployeeRepository,
    NotificationEventRepository,
    RetrievalTaskRepository,
)
from app.models import CartStatus, NotificationType, RetrievalStatus


def make_database(tmp_path: Path) -> Database:
    database = Database(tmp_path / "belltrack.db")
    database.initialize()
    return database


def test_initialization_creates_all_tables(tmp_path: Path) -> None:
    database = make_database(tmp_path)

    with database.read_connection() as connection:
        tables = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = ?", ("table",)
            )
        }

    assert {
        "employees",
        "carts",
        "cart_events",
        "retrieval_tasks",
        "notification_events",
    }.issubset(tables)


def test_repeated_initialization_is_idempotent(tmp_path: Path) -> None:
    database = make_database(tmp_path)
    employee_id = EmployeeRepository(database).create(
        "Alex", "bell_attendant", "staff", "pin-hash"
    )

    database.initialize()
    database.initialize()

    employee = EmployeeRepository(database).get(employee_id)
    assert employee is not None
    assert employee.name == "Alex"


def test_repository_writes_persist_across_connections(tmp_path: Path) -> None:
    path = tmp_path / "belltrack.db"
    first_database = Database(path)
    first_database.initialize()
    carts = CartRepository(first_database)
    created = carts.get_by_number("Cart 01")
    assert created is not None
    carts.update_status(created.id, CartStatus.IN_USE)

    reopened_database = Database(path)
    persisted = CartRepository(reopened_database).get(created.id)

    assert persisted is not None
    assert persisted.status is CartStatus.IN_USE


def test_repository_inserts_related_records(tmp_path: Path) -> None:
    database = make_database(tmp_path)
    employee_id = EmployeeRepository(database).create(
        "Sam", "valet", "staff", "pin-hash"
    )
    cart = CartRepository(database).get_by_number("Cart 01")
    assert cart is not None

    event_id = CartEventRepository(database).create(
        cart.id, "assigned", employee_id
    )
    task_id = RetrievalTaskRepository(database).create(
        cart.id, RetrievalStatus.OPEN, "Guest request"
    )
    notification_id = NotificationEventRepository(database).create(
        cart.id,
        NotificationType.CART_RETRIEVAL_REQUEST,
        "Your cart is on the way.",
        "queued",
    )

    assert event_id > 0
    assert task_id > 0
    assert notification_id > 0


def test_repository_updates(tmp_path: Path) -> None:
    database = make_database(tmp_path)
    employees = EmployeeRepository(database)
    carts = CartRepository(database)
    employee_id = employees.create("Jo", "front_desk", "staff", "pin-hash")
    cart = carts.get_by_number("Cart 01")
    assert cart is not None

    employees.set_active(employee_id, False)
    carts.update_status(cart.id, CartStatus.IN_USE)

    employee = employees.get(employee_id)
    updated_cart = carts.get(cart.id)
    assert employee is not None and employee.active is False
    assert updated_cart is not None and updated_cart.status is CartStatus.IN_USE


def test_transaction_rolls_back_all_repository_writes(tmp_path: Path) -> None:
    database = make_database(tmp_path)
    employees = EmployeeRepository(database)
    carts = CartRepository(database)

    with pytest.raises(RuntimeError, match="cancel operation"):
        with database.transaction() as connection:
            employees.create(
                "Morgan",
                "shift_manager",
                "manager",
                "pin-hash",
                connection=connection,
            )
            carts.update_status(
                cart_id=1, status=CartStatus.IN_USE, connection=connection
            )
            raise RuntimeError("cancel operation")

    with database.read_connection() as connection:
        employee_count = connection.execute(
            "SELECT COUNT(*) FROM employees", ()
        ).fetchone()[0]
        cart_count = connection.execute("SELECT COUNT(*) FROM carts", ()).fetchone()[0]

    assert employee_count == 0
    assert cart_count == 8
    cart = carts.get(1)
    assert cart is not None and cart.status is CartStatus.AVAILABLE


def test_repository_foreign_keys_are_enforced(tmp_path: Path) -> None:
    database = make_database(tmp_path)

    with pytest.raises(Exception, match="FOREIGN KEY constraint failed"):
        CartEventRepository(database).create(999, "missing_cart")


def test_repository_connections_use_wal_mode(tmp_path: Path) -> None:
    database = make_database(tmp_path)

    with closing(database.connect()) as connection:
        mode = connection.execute("PRAGMA journal_mode", ()).fetchone()[0]

    assert mode.lower() == "wal"
