import sqlite3
from pathlib import Path

import pytest

from app.database import CartRepository, Database
from app.models import CartStatus


EXPECTED_CARTS = [f"Cart {number:02d}" for number in range(1, 9)]


@pytest.mark.parametrize("initialization_runs", [1, 2, 5, 20])
def test_exactly_eight_carts_after_any_number_of_initializations(
    tmp_path: Path, initialization_runs: int
) -> None:
    database = Database(tmp_path / "belltrack.db")

    for _ in range(initialization_runs):
        database.initialize()

    carts = CartRepository(database).list_all()
    assert [cart.cart_number for cart in carts] == EXPECTED_CARTS
    assert len(carts) == 8
    assert all(cart.status is CartStatus.AVAILABLE for cart in carts)
    assert all(cart.destination == "Lobby" for cart in carts)


def test_cart_identifiers_are_permanent(tmp_path: Path) -> None:
    database = Database(tmp_path / "belltrack.db")
    database.initialize()

    with database.transaction() as connection, pytest.raises(
        sqlite3.IntegrityError, match="cart identifiers are permanent"
    ):
        connection.execute(
            "UPDATE carts SET cart_number = ? WHERE cart_number = ?",
            ("Replacement", "Cart 01"),
        )


def test_ninth_cart_is_rejected(tmp_path: Path) -> None:
    database = Database(tmp_path / "belltrack.db")
    database.initialize()

    with database.transaction() as connection, pytest.raises(
        sqlite3.IntegrityError, match="exactly 8 carts"
    ):
        connection.execute(
            "INSERT INTO carts (cart_number, status, destination) VALUES (?, ?, ?)",
            ("Cart 09", "available", "Lobby"),
        )


def test_seeded_carts_cannot_be_deleted(tmp_path: Path) -> None:
    database = Database(tmp_path / "belltrack.db")
    database.initialize()

    with database.transaction() as connection, pytest.raises(
        sqlite3.IntegrityError, match="cannot be deleted"
    ):
        connection.execute("DELETE FROM carts WHERE cart_number = ?", ("Cart 01",))
