from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from app.database.connection import Database
from app.models import (
    Cart,
    CartEvent,
    CartPurpose,
    CartStatus,
    BellTrackSettings,
    Employee,
    NotificationType,
    RetrievalStatus,
    TakenBy,
    QRErrorCorrection,
    TableDensity,
    Theme,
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
        first_name: str | None = None,
        last_name: str = "",
    ) -> int:
        if first_name is None:
            first, separator, inferred_last = name.strip().partition(" ")
            last_name = last_name or (inferred_last if separator else "")
        else:
            first = first_name
        display_name = f"{first} {last_name}".strip()
        with _write_connection(self.database, connection) as active_connection:
            cursor = active_connection.execute(
                """
                INSERT INTO employees (
                    name, first_name, last_name, role, access_level, pin_hash, active
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (display_name, first, last_name, role, access_level, pin_hash, int(active)),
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
                SELECT id, name, role, access_level, pin_hash, active, created_at,
                       first_name, last_name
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

    def list_active(self) -> list[Employee]:
        with self.database.read_connection() as connection:
            rows = connection.execute(
                """
                SELECT id, name, role, access_level, pin_hash, active, created_at,
                       first_name, last_name
                FROM employees
                WHERE active = ?
                ORDER BY name, id
                """,
                (1,),
            ).fetchall()
        return [
            Employee(**(dict(row) | {"active": bool(row["active"])}))
            for row in rows
        ]

    def list_all(self) -> list[Employee]:
        with self.database.read_connection() as connection:
            rows = connection.execute(
                """
                SELECT id, name, role, access_level, pin_hash, active, created_at,
                       first_name, last_name
                FROM employees ORDER BY last_name, first_name, id
                """,
                (),
            ).fetchall()
        return [
            Employee(**(dict(row) | {"active": bool(row["active"])}))
            for row in rows
        ]

    def list_active_managers(self) -> list[Employee]:
        return [employee for employee in self.list_active() if employee.access_level == "manager"]


class SettingsRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    @staticmethod
    def _to_settings(row: sqlite3.Row) -> BellTrackSettings:
        values = dict(row)
        values.pop("id", None)
        values.pop("updated_at", None)
        values["default_cart_status"] = CartStatus(values["default_cart_status"])
        values["qr_error_correction"] = QRErrorCorrection(values["qr_error_correction"])
        values["theme"] = Theme(values["theme"])
        values["table_density"] = TableDensity(values["table_density"])
        for name in (
            "preserve_cart_selection",
            "include_cart_number",
            "automatic_backup_enabled",
            "large_text",
        ):
            values[name] = bool(values[name])
        return BellTrackSettings(**values)

    def get(self) -> BellTrackSettings:
        with self.database.read_connection() as connection:
            row = connection.execute(
                """
                SELECT id, hotel_name, bell_desk_name, default_destination,
                       timezone, default_cart_status, default_cart_destination,
                       room_number_pattern, preserve_cart_selection,
                       qr_error_correction, label_width_mm, label_height_mm,
                       include_cart_number, automatic_backup_enabled,
                       backup_interval_hours, backup_retention_count, theme,
                       table_density, large_text, notification_interval_minutes,
                       updated_at
                FROM app_settings WHERE id = ?
                """,
                (1,),
            ).fetchone()
        if row is None:
            raise RuntimeError("BellTrack settings have not been initialized")
        return self._to_settings(row)

    def save(
        self,
        settings: BellTrackSettings,
        *,
        connection: sqlite3.Connection | None = None,
    ) -> None:
        with _write_connection(self.database, connection) as active_connection:
            active_connection.execute(
                """
                UPDATE app_settings SET
                    hotel_name = ?, bell_desk_name = ?, default_destination = ?,
                    timezone = ?, default_cart_status = ?,
                    default_cart_destination = ?, room_number_pattern = ?,
                    preserve_cart_selection = ?, qr_error_correction = ?,
                    label_width_mm = ?, label_height_mm = ?,
                    include_cart_number = ?, automatic_backup_enabled = ?,
                    backup_interval_hours = ?, backup_retention_count = ?,
                    theme = ?, table_density = ?, large_text = ?,
                    notification_interval_minutes = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (
                    settings.hotel_name, settings.bell_desk_name,
                    settings.default_destination, settings.timezone,
                    settings.default_cart_status.value,
                    settings.default_cart_destination, settings.room_number_pattern,
                    int(settings.preserve_cart_selection),
                    settings.qr_error_correction.value, settings.label_width_mm,
                    settings.label_height_mm, int(settings.include_cart_number),
                    int(settings.automatic_backup_enabled),
                    settings.backup_interval_hours, settings.backup_retention_count,
                    settings.theme.value, settings.table_density.value,
                    int(settings.large_text), settings.notification_interval_minutes, 1,
                ),
            )

    def diagnostics(self) -> dict[str, str]:
        with self.database.read_connection() as connection:
            schema_version = str(
                connection.execute("PRAGMA user_version").fetchone()[0]
            )
            integrity = str(connection.execute("PRAGMA quick_check").fetchone()[0])
        return {"Schema version": schema_version, "Database status": integrity}


class CartNotificationQueueRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def enqueue(
        self,
        cart_id: int,
        queued_at: str,
        due_at: str,
        interval_minutes: int,
        *,
        connection: sqlite3.Connection | None = None,
    ) -> None:
        with _write_connection(self.database, connection) as active_connection:
            active_connection.execute(
                """
                INSERT INTO cart_notification_queue (
                    cart_id, queued_at, due_at, interval_minutes
                ) VALUES (?, ?, ?, ?)
                ON CONFLICT(cart_id) DO NOTHING
                """,
                (cart_id, queued_at, due_at, interval_minutes),
            )

    def remove(
        self, cart_id: int, *, connection: sqlite3.Connection | None = None
    ) -> None:
        with _write_connection(self.database, connection) as active_connection:
            active_connection.execute(
                "DELETE FROM cart_notification_queue WHERE cart_id = ?", (cart_id,)
            )

    def list_due_cart_ids(
        self, now: str, *, connection: sqlite3.Connection
    ) -> list[int]:
        rows = connection.execute(
            """
            SELECT queue.cart_id
            FROM cart_notification_queue AS queue
            JOIN carts ON carts.id = queue.cart_id
            WHERE queue.due_at <= ? AND carts.status = ?
            ORDER BY queue.due_at, queue.cart_id
            """,
            (now, CartStatus.ASSIGNED.value),
        ).fetchall()
        return [int(row["cart_id"]) for row in rows]

    def get(self, cart_id: int) -> sqlite3.Row | None:
        with self.database.read_connection() as connection:
            return connection.execute(
                """
                SELECT cart_id, queued_at, due_at, interval_minutes
                FROM cart_notification_queue WHERE cart_id = ?
                """,
                (cart_id,),
            ).fetchone()

    def reschedule(
        self, cart_id: int, due_at: str,
        *, connection: sqlite3.Connection | None = None,
    ) -> None:
        with _write_connection(self.database, connection) as active_connection:
            active_connection.execute(
                "UPDATE cart_notification_queue SET due_at = ? WHERE cart_id = ?",
                (due_at, cart_id),
            )

    def reschedule_all(
        self, interval_minutes: int,
        *, connection: sqlite3.Connection | None = None,
    ) -> None:
        with _write_connection(self.database, connection) as active_connection:
            active_connection.execute(
                """
                UPDATE cart_notification_queue
                SET interval_minutes = ?, due_at = datetime(queued_at, ?)
                """,
                (interval_minutes, f"+{interval_minutes} minutes"),
            )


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

    def update(
        self,
        cart_id: int,
        *,
        status: CartStatus,
        current_floor: str | None,
        room_number: str | None,
        purpose: CartPurpose | None,
        guest_name: str | None,
        guest_email: str | None,
        guest_phone: str | None,
        taken_by: TakenBy | None,
        assigned_employee_id: int | None,
        destination: str | None,
        connection: sqlite3.Connection | None = None,
    ) -> None:
        with _write_connection(self.database, connection) as active_connection:
            active_connection.execute(
                """
                UPDATE carts
                SET status = ?, current_floor = ?, room_number = ?, purpose = ?,
                    guest_name = ?, guest_email = ?, guest_phone = ?, taken_by = ?,
                    assigned_employee_id = ?, destination = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (
                    status.value,
                    current_floor,
                    room_number,
                    None if purpose is None else purpose.value,
                    guest_name,
                    guest_email,
                    guest_phone,
                    None if taken_by is None else taken_by.value,
                    assigned_employee_id,
                    destination,
                    cart_id,
                ),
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
        floor: str | None = None,
        room_number: str | None = None,
        purpose: CartPurpose | None = None,
        notes: str | None = None,
        *,
        connection: sqlite3.Connection | None = None,
    ) -> int:
        with _write_connection(self.database, connection) as active_connection:
            cursor = active_connection.execute(
                """
                INSERT INTO cart_events (
                    cart_id, employee_id, action, previous_status, new_status,
                    floor, room_number, purpose, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cart_id,
                    employee_id,
                    action,
                    None if previous_status is None else previous_status.value,
                    None if new_status is None else new_status.value,
                    floor,
                    room_number,
                    None if purpose is None else purpose.value,
                    notes,
                ),
            )
            assert cursor.lastrowid is not None
            return cursor.lastrowid

    @staticmethod
    def _to_event(row: sqlite3.Row) -> CartEvent:
        values = dict(row)
        values["previous_status"] = (
            None
            if values["previous_status"] is None
            else CartStatus(values["previous_status"])
        )
        values["new_status"] = (
            None
            if values["new_status"] is None
            else CartStatus(values["new_status"])
        )
        values["purpose"] = (
            None if values["purpose"] is None else CartPurpose(values["purpose"])
        )
        return CartEvent(**values)

    def list_for_cart(self, cart_id: int) -> list[CartEvent]:
        with self.database.read_connection() as connection:
            rows = connection.execute(
                """
                SELECT id, cart_id, employee_id, action, previous_status,
                       new_status, floor, room_number, purpose, notes, created_at
                FROM cart_events
                WHERE cart_id = ?
                ORDER BY id
                """,
                (cart_id,),
            ).fetchall()
        return [self._to_event(row) for row in rows]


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
