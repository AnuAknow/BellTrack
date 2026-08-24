import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from app.database import Database


def initialized_database(tmp_path: Path) -> Database:
    database = Database(tmp_path / "belltrack.db")
    database.initialize()
    return database


def insert_employee(
    connection: sqlite3.Connection,
    number: int,
    *,
    role: str = "bell_attendant",
    access_level: str = "staff",
    active: int = 1,
) -> int:
    cursor = connection.execute(
        """
        INSERT INTO employees (name, role, access_level, pin_hash, active)
        VALUES (?, ?, ?, ?, ?)
        """,
        (f"Employee {number}", role, access_level, f"hash-{number}", active),
    )
    assert cursor.lastrowid is not None
    return cursor.lastrowid


def test_employees_table_has_required_fields(tmp_path: Path) -> None:
    database = initialized_database(tmp_path)

    with closing(database.connect()) as connection:
        fields = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM pragma_table_info(?)", ("employees",)
            )
        }

    assert fields == {
        "id",
        "name",
        "first_name",
        "last_name",
        "role",
        "access_level",
        "pin_hash",
        "active",
        "created_at",
    }


@pytest.mark.parametrize(
    "role", ["front_desk", "valet", "bell_attendant", "shift_manager"]
)
def test_employees_accept_supported_roles(tmp_path: Path, role: str) -> None:
    database = initialized_database(tmp_path)

    with closing(database.connect()) as connection, connection:
        insert_employee(connection, 1, role=role)


@pytest.mark.parametrize("access_level", ["staff", "manager"])
def test_employees_accept_supported_access_levels(
    tmp_path: Path, access_level: str
) -> None:
    database = initialized_database(tmp_path)

    with closing(database.connect()) as connection, connection:
        insert_employee(connection, 1, access_level=access_level)


@pytest.mark.parametrize(
    ("role", "access_level"),
    [("porter", "staff"), ("bell_attendant", "administrator")],
)
def test_employees_reject_unsupported_values(
    tmp_path: Path, role: str, access_level: str
) -> None:
    database = initialized_database(tmp_path)

    with closing(database.connect()) as connection, pytest.raises(
        sqlite3.IntegrityError
    ):
        insert_employee(connection, 1, role=role, access_level=access_level)


def test_employees_limit_active_records_to_eight(tmp_path: Path) -> None:
    database = initialized_database(tmp_path)

    with closing(database.connect()) as connection, connection:
        for number in range(1, 9):
            insert_employee(connection, number)

        with pytest.raises(
            sqlite3.IntegrityError, match="maximum active employees is 8"
        ):
            insert_employee(connection, 9)

        inactive_id = insert_employee(connection, 9, active=0)
        with pytest.raises(
            sqlite3.IntegrityError, match="maximum active employees is 8"
        ):
            connection.execute(
                "UPDATE employees SET active = 1 WHERE id = ?", (inactive_id,)
            )
