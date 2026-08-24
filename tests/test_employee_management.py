from pathlib import Path

import pytest

from app.database import Database, EmployeeRepository
from app.models import InvalidSettings, UnauthorizedOperation
from app.services import SettingsService


def setup_service(tmp_path: Path) -> tuple[Database, SettingsService]:
    database = Database(tmp_path / "belltrack.db")
    database.initialize()
    return database, SettingsService(database)


def test_employee_id_and_date_are_generated_on_insert(tmp_path: Path) -> None:
    _, service = setup_service(tmp_path)
    employee = service.create_employee(
        "Morgan", "Lee", "manager", "shift_manager", "2468", "2468", True, None
    )
    assert employee.id > 0
    assert employee.first_name == "Morgan"
    assert employee.last_name == "Lee"
    assert employee.access_level == "manager"
    assert employee.role == "shift_manager"
    assert employee.created_at


def test_first_employee_must_be_manager(tmp_path: Path) -> None:
    _, service = setup_service(tmp_path)
    with pytest.raises(UnauthorizedOperation, match="first BellTrack employee"):
        service.create_employee(
            "Alex", "Jones", "staff", "bell_attendant", "2468", "2468", True, None
        )


def test_active_manager_can_add_employee(tmp_path: Path) -> None:
    _, service = setup_service(tmp_path)
    manager = service.create_employee(
        "Morgan", "Lee", "manager", "shift_manager", "2468", "2468", True, None
    )
    staff = service.create_employee(
        "Alex", "Jones", "staff", "bell_attendant", "1357", "1357", True,
        manager.id,
    )
    assert staff.display_name == "Alex Jones"
    assert [employee.id for employee in service.list_employees()] == [staff.id, manager.id]
    assert service.verify_pin("1357", staff.pin_hash)
    assert not service.verify_pin("0000", staff.pin_hash)
    assert "1357" not in staff.pin_hash


def test_legacy_employee_name_is_migrated(tmp_path: Path) -> None:
    database, _ = setup_service(tmp_path)
    employee_id = EmployeeRepository(database).create(
        "Taylor Smith", "front_desk", "staff", "hash"
    )
    database.initialize()
    employee = EmployeeRepository(database).get(employee_id)
    assert employee is not None
    assert employee.first_name == "Taylor"
    assert employee.last_name == "Smith"


@pytest.mark.parametrize(
    ("pin", "confirmation"),
    [("123", "123"), ("123456789", "123456789"), ("12ab", "12ab"), ("2468", "1357")],
)
def test_invalid_or_mismatched_pin_is_rejected(
    tmp_path: Path, pin: str, confirmation: str
) -> None:
    _, service = setup_service(tmp_path)
    with pytest.raises(InvalidSettings):
        service.create_employee(
            "Morgan", "Lee", "manager", "shift_manager", pin, confirmation,
            True, None,
        )
