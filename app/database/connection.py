from __future__ import annotations

import sqlite3
import sys
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from app.models import CartStatus, DEFAULT_SETTINGS

SEEDED_CART_NUMBERS = tuple(f"Cart {number:02d}" for number in range(1, 9))


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path

    @classmethod
    def default(cls) -> "Database":
        if getattr(sys, "frozen", False):
            application_root = Path(sys.executable).resolve().parent
        else:
            application_root = Path(__file__).resolve().parents[2]
        return cls(application_root / "data" / "belltrack.db")

    def connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        journal_mode = connection.execute("PRAGMA journal_mode = WAL").fetchone()[0]
        if journal_mode.lower() != "wal":
            connection.close()
            raise RuntimeError(f"Unable to enable SQLite WAL mode: {journal_mode}")
        return connection

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        connection = self.connect()
        try:
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    @contextmanager
    def read_connection(self) -> Iterator[sqlite3.Connection]:
        with closing(self.connect()) as connection:
            yield connection

    def initialize(self) -> None:
        with closing(self.connect()) as connection, connection:
            cart_columns = {
                row["name"]
                for row in connection.execute(
                    "SELECT name FROM pragma_table_info(?)", ("carts",)
                ).fetchall()
            }
            legacy_carts = "code" in cart_columns and "cart_number" not in cart_columns
            if legacy_carts:
                connection.execute("ALTER TABLE carts RENAME TO carts_legacy")

            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS employees (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    first_name TEXT NOT NULL DEFAULT '',
                    last_name TEXT NOT NULL DEFAULT '',
                    role TEXT NOT NULL CHECK (
                        role IN (
                            'front_desk',
                            'valet',
                            'bell_attendant',
                            'shift_manager'
                        )
                    ),
                    access_level TEXT NOT NULL CHECK (
                        access_level IN ('staff', 'manager')
                    ),
                    pin_hash TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS carts (
                    id INTEGER PRIMARY KEY,
                    cart_number TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL,
                    current_floor TEXT,
                    room_number TEXT,
                    purpose TEXT,
                    guest_name TEXT,
                    guest_email TEXT,
                    guest_phone TEXT,
                    taken_by TEXT,
                    assigned_employee_id INTEGER,
                    destination TEXT,
                    started_at TEXT,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (assigned_employee_id) REFERENCES employees(id)
                );

                CREATE TABLE IF NOT EXISTS cart_events (
                    id INTEGER PRIMARY KEY,
                    cart_id INTEGER NOT NULL,
                    employee_id INTEGER,
                    action TEXT NOT NULL,
                    previous_status TEXT,
                    new_status TEXT,
                    floor TEXT,
                    room_number TEXT,
                    purpose TEXT,
                    notes TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (cart_id) REFERENCES carts(id),
                    FOREIGN KEY (employee_id) REFERENCES employees(id)
                );

                CREATE TABLE IF NOT EXISTS retrieval_tasks (
                    id INTEGER PRIMARY KEY,
                    cart_id INTEGER NOT NULL,
                    floor TEXT,
                    room_number TEXT,
                    guest_name TEXT,
                    guest_phone TEXT,
                    reason TEXT,
                    status TEXT NOT NULL,
                    assigned_employee_id INTEGER,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    completed_at TEXT,
                    FOREIGN KEY (cart_id) REFERENCES carts(id),
                    FOREIGN KEY (assigned_employee_id) REFERENCES employees(id)
                );

                CREATE TABLE IF NOT EXISTS notification_events (
                    id INTEGER PRIMARY KEY,
                    cart_id INTEGER NOT NULL,
                    notification_type TEXT NOT NULL,
                    guest_phone TEXT,
                    guest_email TEXT,
                    message TEXT NOT NULL,
                    delivery_status TEXT NOT NULL,
                    response TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    responded_at TEXT,
                    FOREIGN KEY (cart_id) REFERENCES carts(id)
                );

                CREATE TABLE IF NOT EXISTS app_settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    hotel_name TEXT NOT NULL,
                    bell_desk_name TEXT NOT NULL,
                    default_destination TEXT NOT NULL,
                    timezone TEXT NOT NULL,
                    default_cart_status TEXT NOT NULL,
                    default_cart_destination TEXT NOT NULL,
                    room_number_pattern TEXT NOT NULL,
                    preserve_cart_selection INTEGER NOT NULL CHECK (preserve_cart_selection IN (0, 1)),
                    qr_error_correction TEXT NOT NULL CHECK (qr_error_correction IN ('L', 'M', 'Q', 'H')),
                    label_width_mm REAL NOT NULL CHECK (label_width_mm > 0),
                    label_height_mm REAL NOT NULL CHECK (label_height_mm > 0),
                    include_cart_number INTEGER NOT NULL CHECK (include_cart_number IN (0, 1)),
                    automatic_backup_enabled INTEGER NOT NULL CHECK (automatic_backup_enabled IN (0, 1)),
                    backup_interval_hours INTEGER NOT NULL CHECK (backup_interval_hours BETWEEN 1 AND 168),
                    backup_retention_count INTEGER NOT NULL CHECK (backup_retention_count BETWEEN 1 AND 100),
                    notification_interval_minutes INTEGER NOT NULL DEFAULT 15 CHECK (
                        notification_interval_minutes IN (5, 10, 15, 20, 30, 40)
                    ),
                    theme TEXT NOT NULL CHECK (theme IN ('system', 'light', 'dark')),
                    table_density TEXT NOT NULL CHECK (table_density IN ('comfortable', 'compact')),
                    large_text INTEGER NOT NULL CHECK (large_text IN (0, 1)),
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS cart_notification_queue (
                    cart_id INTEGER PRIMARY KEY,
                    queued_at TEXT NOT NULL,
                    due_at TEXT NOT NULL,
                    interval_minutes INTEGER NOT NULL CHECK (
                        interval_minutes IN (5, 10, 15, 20, 30, 40)
                    ),
                    FOREIGN KEY (cart_id) REFERENCES carts(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS cart_notification_queue_due_idx
                    ON cart_notification_queue(due_at);

                CREATE INDEX IF NOT EXISTS cart_events_cart_id_idx
                    ON cart_events(cart_id);
                CREATE INDEX IF NOT EXISTS retrieval_tasks_cart_id_idx
                    ON retrieval_tasks(cart_id);
                CREATE INDEX IF NOT EXISTS retrieval_tasks_status_idx
                    ON retrieval_tasks(status);
                CREATE INDEX IF NOT EXISTS notification_events_cart_id_idx
                    ON notification_events(cart_id);

                CREATE TRIGGER IF NOT EXISTS carts_limit_insert
                BEFORE INSERT ON carts
                WHEN (SELECT COUNT(*) FROM carts) >= 8
                BEGIN
                    SELECT RAISE(ABORT, 'BellTrack supports exactly 8 carts');
                END;

                CREATE TRIGGER IF NOT EXISTS carts_permanent_identifier
                BEFORE UPDATE OF id, cart_number ON carts
                WHEN NEW.id != OLD.id OR NEW.cart_number != OLD.cart_number
                BEGIN
                    SELECT RAISE(ABORT, 'cart identifiers are permanent');
                END;

                CREATE TRIGGER IF NOT EXISTS carts_prevent_delete
                BEFORE DELETE ON carts
                BEGIN
                    SELECT RAISE(ABORT, 'BellTrack carts cannot be deleted');
                END;

                CREATE TRIGGER IF NOT EXISTS employees_limit_active_insert
                BEFORE INSERT ON employees
                WHEN NEW.active = 1
                  AND (SELECT COUNT(*) FROM employees WHERE active = 1) >= 8
                BEGIN
                    SELECT RAISE(ABORT, 'maximum active employees is 8');
                END;

                CREATE TRIGGER IF NOT EXISTS employees_limit_active_update
                BEFORE UPDATE OF active ON employees
                WHEN NEW.active = 1
                  AND OLD.active = 0
                  AND (SELECT COUNT(*) FROM employees WHERE active = 1) >= 8
                BEGIN
                    SELECT RAISE(ABORT, 'maximum active employees is 8');
                END;
                """
            )

            if legacy_carts:
                legacy_rows = connection.execute(
                    """
                    SELECT status, location, updated_at
                    FROM carts_legacy
                    ORDER BY id
                    LIMIT ?
                    """,
                    (8,),
                ).fetchall()
                for cart_number, row in zip(SEEDED_CART_NUMBERS, legacy_rows):
                    connection.execute(
                        """
                        INSERT INTO carts (
                            cart_number, status, destination, updated_at
                        ) VALUES (?, ?, ?, ?)
                        """,
                        (
                            cart_number,
                            row["status"],
                            row["location"],
                            row["updated_at"],
                        ),
                    )
                connection.execute("DROP TABLE carts_legacy")

            connection.executemany(
                """
                INSERT INTO carts (cart_number, status, destination)
                SELECT ?, ?, ?
                WHERE NOT EXISTS (
                    SELECT 1 FROM carts WHERE cart_number = ?
                )
                """,
                [
                    (cart_number, CartStatus.AVAILABLE.value, "Lobby", cart_number)
                    for cart_number in SEEDED_CART_NUMBERS
                ],
            )

            employee_columns = {
                row["name"]
                for row in connection.execute(
                    "SELECT name FROM pragma_table_info(?)", ("employees",)
                ).fetchall()
            }
            if "first_name" not in employee_columns:
                connection.execute(
                    "ALTER TABLE employees ADD COLUMN first_name TEXT NOT NULL DEFAULT ''"
                )
            if "last_name" not in employee_columns:
                connection.execute(
                    "ALTER TABLE employees ADD COLUMN last_name TEXT NOT NULL DEFAULT ''"
                )
            legacy_employees = connection.execute(
                "SELECT id, name FROM employees WHERE first_name = ?", ("",)
            ).fetchall()
            for employee in legacy_employees:
                first_name, separator, last_name = employee["name"].strip().partition(" ")
                connection.execute(
                    "UPDATE employees SET first_name = ?, last_name = ? WHERE id = ?",
                    (first_name, last_name if separator else "", employee["id"]),
                )

            settings_columns = {
                row["name"]
                for row in connection.execute(
                    "SELECT name FROM pragma_table_info(?)", ("app_settings",)
                ).fetchall()
            }
            if "notification_interval_minutes" not in settings_columns:
                connection.execute(
                    """
                    ALTER TABLE app_settings
                    ADD COLUMN notification_interval_minutes INTEGER NOT NULL DEFAULT 15
                    CHECK (notification_interval_minutes IN (5, 10, 15, 20, 30, 40))
                    """
                )

            settings = DEFAULT_SETTINGS
            connection.execute(
                """
                INSERT INTO app_settings (
                    id, hotel_name, bell_desk_name, default_destination, timezone,
                    default_cart_status, default_cart_destination, room_number_pattern,
                    preserve_cart_selection, qr_error_correction, label_width_mm,
                    label_height_mm, include_cart_number, automatic_backup_enabled,
                    backup_interval_hours, backup_retention_count, theme, table_density,
                    large_text, notification_interval_minutes
                )
                SELECT ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                WHERE NOT EXISTS (SELECT 1 FROM app_settings WHERE id = ?)
                """,
                (
                    1, settings.hotel_name, settings.bell_desk_name,
                    settings.default_destination, settings.timezone,
                    settings.default_cart_status.value, settings.default_cart_destination,
                    settings.room_number_pattern, int(settings.preserve_cart_selection),
                    settings.qr_error_correction.value, settings.label_width_mm,
                    settings.label_height_mm, int(settings.include_cart_number),
                    int(settings.automatic_backup_enabled), settings.backup_interval_hours,
                    settings.backup_retention_count, settings.theme.value,
                    settings.table_density.value, int(settings.large_text),
                    settings.notification_interval_minutes, 1,
                ),
            )
