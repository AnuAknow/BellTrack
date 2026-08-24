from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from app.database.connection import Database
from app.models import (
    Cart,
    CartPurpose,
    CartStatus,
    Employee,
    NotificationType,
    RetrievalStatus,
    TakenBy,
)


@contextmanager
def _write_connection(
    database: Database, connection: sqlite3.Connection | None
) -> Iterator[sqlite3.Connection]:
    if connection is not None:
        yield connection
        return
    with database.transaction() as owned_connection:
        yield owned_connection


class EmployeeRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def create(
        self,
        name: str,
        role: str,
        access_level: str,
        pin_hash: str,
        active: bool = True,
        *,
        connection: sqlite3.Connection | None = None,
    ) -> int:
        with _write_connection(self.database, connection) as active_connection:
            cursor = active_connection.execute(
                """
                INSERT INTO employees (name, role, access_level, pin_hash, active)
                VALUES (?, ?, ?, ?, ?)
                """,
                (name, role, access_level, pin_hash, int(active)),
            )
            assert cursor.lastrowid is not None
            return cursor.lastrowid

    def set_active(
        self,
        employee_id: int,
        active: bool,
        *,
        connection: sqlite3.Connection | None = None,
    ) -> None:
        with _write_connection(self.database, connection) as active_connection:
            active_connection.execute(
                "UPDATE employees SET active = ? WHERE id = ?",
                (int(active), employee_id),
            )

    def get(self, employee_id: int) -> Employee | None:
        with self.database.read_connection() as connection:
            row = connection.execute(
                """
                SELECT id, name, role, access_level, pin_hash, active, created_at
                FROM employees
                WHERE id = ?
                """,
                (employee_id,),
            ).fetchone()
        if row is None:
            return None
        values = dict(row)
        values["active"] = bool(values["active"])
        return Employee(**values)


class CartRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    @staticmethod
    def _to_cart(row: sqlite3.Row) -> Cart:
        values = dict(row)
        values["status"] = CartStatus(values["status"])
        values["purpose"] = (
            None if values["purpose"] is None else CartPurpose(values["purpose"])
        )
        values["taken_by"] = (
            None if values["taken_by"] is None else TakenBy(values["taken_by"])
        )
        return Cart(**values)

    def get_by_number(self, cart_number: str) -> Cart | None:
        with self.database.read_connection() as connection:
            row = connection.execute(
                """
                SELECT id, cart_number, status, current_floor, room_number,
                       purpose, guest_name, guest_email, guest_phone, taken_by,
                       assigned_employee_id, destination, started_at, updated_at
                FROM carts
                WHERE cart_number = ?
                """,
                (cart_number,),
            ).fetchone()
        return None if row is None else self._to_cart(row)

    def list_all(self) -> list[Cart]:
        with self.database.read_connection() as connection:
            rows = connection.execute(
                """
                SELECT id, cart_number, status, current_floor, room_number,
                       purpose, guest_name, guest_email, guest_phone, taken_by,
                       assigned_employee_id, destination, started_at, updated_at
                FROM carts
                ORDER BY cart_number
                """,
                (),
            ).fetchall()
        return [self._to_cart(row) for row in rows]

    def get(self, cart_id: int) -> Cart | None:
        with self.database.read_connection() as connection:
            row = connection.execute(
                """
                SELECT id, cart_number, status, current_floor, room_number,
                       purpose, guest_name, guest_email, guest_phone, taken_by,
                       assigned_employee_id, destination, started_at, updated_at
                FROM carts
                WHERE id = ?
                """,
                (cart_id,),
            ).fetchone()
        return None if row is None else self._to_cart(row)

    def update_status(
        self,
        cart_id: int,
        status: CartStatus,
        *,
        connection: sqlite3.Connection | None = None,
    ) -> None:
        with _write_connection(self.database, connection) as active_connection:
            active_connection.execute(
                """
                UPDATE carts
                SET status = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (status.value, cart_id),
            )


class CartEventRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def create(
        self,
        cart_id: int,
        action: str,
        employee_id: int | None = None,
        previous_status: CartStatus | None = None,
        new_status: CartStatus | None = None,
        purpose: CartPurpose | None = None,
        *,
        connection: sqlite3.Connection | None = None,
    ) -> int:
        with _write_connection(self.database, connection) as active_connection:
            cursor = active_connection.execute(
                """
                INSERT INTO cart_events (
                    cart_id, employee_id, action, previous_status, new_status,
                    purpose
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    cart_id,
                    employee_id,
                    action,
                    None if previous_status is None else previous_status.value,
                    None if new_status is None else new_status.value,
                    None if purpose is None else purpose.value,
                ),
            )
            assert cursor.lastrowid is not None
            return cursor.lastrowid


class RetrievalTaskRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def create(
        self,
        cart_id: int,
        status: RetrievalStatus,
        reason: str | None = None,
        *,
        connection: sqlite3.Connection | None = None,
    ) -> int:
        with _write_connection(self.database, connection) as active_connection:
            cursor = active_connection.execute(
                """
                INSERT INTO retrieval_tasks (cart_id, reason, status)
                VALUES (?, ?, ?)
                """,
                (cart_id, reason, status.value),
            )
            assert cursor.lastrowid is not None
            return cursor.lastrowid


class NotificationEventRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def create(
        self,
        cart_id: int,
        notification_type: NotificationType,
        message: str,
        delivery_status: str,
        *,
        connection: sqlite3.Connection | None = None,
    ) -> int:
        with _write_connection(self.database, connection) as active_connection:
            cursor = active_connection.execute(
                """
                INSERT INTO notification_events (
                    cart_id, notification_type, message, delivery_status
                ) VALUES (?, ?, ?, ?)
                """,
                (cart_id, notification_type.value, message, delivery_status),
            )
            assert cursor.lastrowid is not None
            return cursor.lastrowid
