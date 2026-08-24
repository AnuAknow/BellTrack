from contextlib import closing
from pathlib import Path

from app.database import Database


def test_database_enables_foreign_keys_and_wal(tmp_path: Path) -> None:
    database = Database(tmp_path / "belltrack.db")
    database.initialize()

    with closing(database.connect()) as connection:
        foreign_keys = connection.execute("PRAGMA foreign_keys").fetchone()[0]
        journal_mode = connection.execute("PRAGMA journal_mode").fetchone()[0]

    assert foreign_keys == 1
    assert journal_mode.lower() == "wal"


def test_default_database_uses_project_data_directory() -> None:
    database = Database.default()

    assert database.path.name == "belltrack.db"
    assert database.path.parent.name == "data"
