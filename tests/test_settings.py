from dataclasses import replace
from pathlib import Path

import pytest

from app.database import Database, EmployeeRepository, SettingsRepository
from app.models import DEFAULT_SETTINGS, InvalidSettings, Theme, UnauthorizedOperation
from app.services import SettingsService


def setup_settings(tmp_path: Path):
    database = Database(tmp_path / "belltrack.db")
    database.initialize()
    return database, SettingsService(database)


def test_settings_defaults_are_initialized_once_and_persist(tmp_path: Path) -> None:
    database, service = setup_settings(tmp_path)
    assert service.get_settings() == DEFAULT_SETTINGS
    manager_id = EmployeeRepository(database).create(
        "Morgan", "shift_manager", "manager", "hash"
    )
    service.save(replace(DEFAULT_SETTINGS, hotel_name="Harbor Hotel"), manager_id)

    database.initialize()
    database.initialize()

    assert SettingsRepository(database).get().hotel_name == "Harbor Hotel"
    with database.read_connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM app_settings", ()).fetchone()[0] == 1


def test_only_active_manager_can_save(tmp_path: Path) -> None:
    database, service = setup_settings(tmp_path)
    staff_id = EmployeeRepository(database).create(
        "Alex", "bell_attendant", "staff", "hash"
    )
    with pytest.raises(UnauthorizedOperation):
        service.save(replace(DEFAULT_SETTINGS, theme=Theme.DARK), staff_id)
    assert service.get_settings().theme is Theme.SYSTEM


@pytest.mark.parametrize(
    "settings",
    [
        replace(DEFAULT_SETTINGS, hotel_name=" "),
        replace(DEFAULT_SETTINGS, room_number_pattern="["),
        replace(DEFAULT_SETTINGS, label_width_mm=0),
        replace(DEFAULT_SETTINGS, backup_interval_hours=169),
        replace(DEFAULT_SETTINGS, backup_retention_count=0),
        replace(DEFAULT_SETTINGS, notification_interval_minutes=25),
    ],
)
def test_invalid_settings_are_rejected(tmp_path: Path, settings) -> None:
    database, service = setup_settings(tmp_path)
    manager_id = EmployeeRepository(database).create(
        "Morgan", "shift_manager", "manager", "hash"
    )
    with pytest.raises(InvalidSettings):
        service.save(settings, manager_id)
    assert service.get_settings() == DEFAULT_SETTINGS


def test_restore_defaults_changes_only_selected_category() -> None:
    changed = replace(DEFAULT_SETTINGS, hotel_name="Changed", theme=Theme.DARK)
    restored = SettingsService.restore_category(changed, "General")
    assert restored.hotel_name == DEFAULT_SETTINGS.hotel_name
    assert restored.theme is Theme.DARK
