import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from app.database import Database


EXPECTED_FIELDS = {
    "carts": {
        "id",
        "cart_number",
        "status",
        "current_floor",
        "room_number",
        "purpose",
        "guest_name",
        "guest_email",
        "guest_phone",
        "taken_by",
        "assigned_employee_id",
        "destination",
        "started_at",
        "updated_at",
    },
    "cart_events": {
        "id",
        "cart_id",
        "employee_id",
        "action",
        "previous_status",
        "new_status",
        "floor",
        "room_number",
        "purpose",
        "notes",
        "created_at",
    },
    "retrieval_tasks": {
        "id",
        "cart_id",
        "floor",
        "room_number",
        "guest_name",
        "guest_phone",
        "reason",
        "status",
        "assigned_employee_id",
        "created_at",
        "completed_at",
    },
    "notification_events": {
        "id",
        "cart_id",
        "notification_type",
        "guest_phone",
        "guest_email",
        "message",
        "delivery_status",
        "response",
        "created_at",
        "responded_at",
    },
}


def test_operational_tables_have_required_fields(tmp_path: Path) -> None:
    database = Database(tmp_path / "belltrack.db")
    database.initialize()

    with closing(database.connect()) as connection:
        for table, expected_fields in EXPECTED_FIELDS.items():
            actual_fields = {
                row["name"]
                for row in connection.execute(
                    "SELECT name FROM pragma_table_info(?)", (table,)
                )
            }
            assert actual_fields == expected_fields


def test_operational_tables_enforce_foreign_keys(tmp_path: Path) -> None:
    database = Database(tmp_path / "belltrack.db")
    database.initialize()

    with closing(database.connect()) as connection, pytest.raises(
        sqlite3.IntegrityError
    ):
        connection.execute(
            "INSERT INTO cart_events (cart_id, action) VALUES (?, ?)",
            (999, "missing_cart"),
        )


def test_legacy_cart_rows_are_migrated(tmp_path: Path) -> None:
    database = Database(tmp_path / "belltrack.db")
    with closing(database.connect()) as connection, connection:
        connection.execute(
            """
            CREATE TABLE carts (
                id INTEGER PRIMARY KEY,
                code TEXT NOT NULL UNIQUE,
                location TEXT NOT NULL,
                status TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            "INSERT INTO carts (code, location, status) VALUES (?, ?, ?)",
            ("CART-001", "Lobby", "available"),
        )

    database.initialize()

    with closing(database.connect()) as connection:
        row = connection.execute(
            "SELECT cart_number, destination, status FROM carts"
        ).fetchone()

    assert row is not None
    assert dict(row) == {
        "cart_number": "Cart 01",
        "destination": "Lobby",
        "status": "available",
    }
