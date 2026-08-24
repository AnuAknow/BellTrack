from __future__ import annotations

import importlib.metadata
import re
import hashlib
import secrets
import sqlite3
import sqlite3
import sys
from dataclasses import replace
from pathlib import Path

from app.database import (
    CartNotificationQueueRepository, Database, EmployeeRepository,
    SettingsRepository,
)
from app.models import (
    DEFAULT_SETTINGS,
    BellTrackSettings,
    EmployeeNotFound,
    InvalidSettings,
    EmployeeLimitReached,
    UnauthorizedOperation,
)


class SettingsService:
    def __init__(self, database: Database) -> None:
        self.database = database
        self.settings = SettingsRepository(database)
        self.employees = EmployeeRepository(database)
        self.notification_queue = CartNotificationQueueRepository(database)

    def get_settings(self) -> BellTrackSettings:
        return self.settings.get()

    def list_active_managers(self):
        return self.employees.list_active_managers()

    def list_employees(self):
        return self.employees.list_all()

    def _require_manager(self, manager_id: int) -> None:
        employee = self.employees.get(manager_id)
        if employee is None:
            raise EmployeeNotFound(f"Employee {manager_id} was not found.")
        if not employee.active or employee.access_level != "manager":
            raise UnauthorizedOperation("An active manager is required for this operation.")

    def create_employee(
        self,
        first_name: str,
        last_name: str,
        permission: str,
        position: str,
        pin: str,
        pin_confirmation: str,
        active: bool,
        manager_id: int | None,
    ):
        first_name = first_name.strip()
        last_name = last_name.strip()
        if not first_name or not last_name:
            raise InvalidSettings("Employee first and last names are required.")
        if permission not in {"staff", "manager"}:
            raise InvalidSettings("Select a supported employee permission.")
        if position not in {
            "front_desk", "valet", "bell_attendant", "shift_manager"
        }:
            raise InvalidSettings("Select a supported employee position.")
        if not pin.isdigit() or not 4 <= len(pin) <= 8:
            raise InvalidSettings("Employee PIN must contain 4 to 8 digits.")
        if pin != pin_confirmation:
            raise InvalidSettings("Employee PIN confirmation does not match.")
        employees = self.employees.list_all()
        if employees:
            if manager_id is None:
                raise UnauthorizedOperation("An active manager is required to add employees.")
            self._require_manager(manager_id)
        elif permission != "manager" or not active:
            raise UnauthorizedOperation(
                "The first BellTrack employee must be an active manager."
            )
        pin_hash = self.hash_pin(pin)
        try:
            employee_id = self.employees.create(
                first_name,
                position,
                permission,
                pin_hash,
                active,
                first_name=first_name,
                last_name=last_name,
            )
        except sqlite3.IntegrityError as error:
            if "maximum active employees" in str(error):
                raise EmployeeLimitReached("Maximum active employees is 8.") from error
            raise
        employee = self.employees.get(employee_id)
        assert employee is not None
        return employee

    @staticmethod
    def hash_pin(pin: str) -> str:
        salt = secrets.token_bytes(16)
        iterations = 200_000
        digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, iterations)
        return f"pbkdf2_sha256${iterations}${salt.hex()}${digest.hex()}"

    @staticmethod
    def verify_pin(pin: str, encoded: str) -> bool:
        try:
            algorithm, iterations, salt, expected = encoded.split("$", 3)
            if algorithm != "pbkdf2_sha256":
                return False
            actual = hashlib.pbkdf2_hmac(
                "sha256", pin.encode(), bytes.fromhex(salt), int(iterations)
            )
            return secrets.compare_digest(actual.hex(), expected)
        except (ValueError, TypeError):
            return False

    @staticmethod
    def validate(settings: BellTrackSettings) -> None:
        if not settings.hotel_name.strip():
            raise InvalidSettings("Hotel name is required.")
        if not settings.bell_desk_name.strip():
            raise InvalidSettings("Bell desk name is required.")
        if not settings.default_destination.strip() or not settings.default_cart_destination.strip():
            raise InvalidSettings("Default destinations are required.")
        try:
            re.compile(settings.room_number_pattern)
        except re.error as error:
            raise InvalidSettings(f"Room-number pattern is invalid: {error}") from error
        if settings.label_width_mm <= 0 or settings.label_height_mm <= 0:
            raise InvalidSettings("QR label dimensions must be greater than zero.")
        if not 1 <= settings.backup_interval_hours <= 168:
            raise InvalidSettings("Backup interval must be from 1 to 168 hours.")
        if not 1 <= settings.backup_retention_count <= 100:
            raise InvalidSettings("Backup retention must be from 1 to 100 copies.")
        if settings.notification_interval_minutes not in {5, 10, 15, 20, 30, 40}:
            raise InvalidSettings("Notification interval must be 5, 10, 15, 20, 30, or 40 minutes.")

    def save(self, settings: BellTrackSettings, manager_id: int) -> BellTrackSettings:
        self._require_manager(manager_id)
        self.validate(settings)
        previous = self.settings.get()
        normalized = replace(
            settings,
            hotel_name=settings.hotel_name.strip(),
            bell_desk_name=settings.bell_desk_name.strip(),
            default_destination=settings.default_destination.strip(),
            default_cart_destination=settings.default_cart_destination.strip(),
        )
        with self.database.transaction() as connection:
            self.settings.save(normalized, connection=connection)
            if (
                previous.notification_interval_minutes
                != normalized.notification_interval_minutes
            ):
                self.notification_queue.reschedule_all(
                    normalized.notification_interval_minutes, connection=connection
                )
        return normalized

    @staticmethod
    def restore_category(settings: BellTrackSettings, category: str) -> BellTrackSettings:
        names = {
            "General": ("hotel_name", "bell_desk_name", "default_destination", "timezone"),
            "QR Labels": ("qr_error_correction", "label_width_mm", "label_height_mm", "include_cart_number"),
            "Cart Operations": ("default_cart_status", "default_cart_destination", "room_number_pattern", "preserve_cart_selection"),
            "Backup and Database": ("automatic_backup_enabled", "backup_interval_hours", "backup_retention_count"),
            "Notifications": ("notification_interval_minutes",),
            "Appearance": ("theme", "table_density", "large_text"),
        }.get(category, ())
        return replace(settings, **{name: getattr(DEFAULT_SETTINGS, name) for name in names})

    def diagnostics(self) -> dict[str, str]:
        try:
            pyside_version = importlib.metadata.version("PySide6-Essentials")
        except importlib.metadata.PackageNotFoundError:
            pyside_version = "Unavailable"
        path = Path(self.database.path).resolve()
        return {
            "BellTrack version": "0.0.1",
            "Python": sys.version.split()[0],
            "PySide6": pyside_version,
            "SQLite": sqlite3.sqlite_version,
            **self.settings.diagnostics(),
            "Database path": str(path),
            "Database size": f"{path.stat().st_size:,} bytes" if path.exists() else "0 bytes",
        }
