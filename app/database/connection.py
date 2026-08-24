from __future__ import annotations

import sqlite3
import sys
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from app.models import CartStatus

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
