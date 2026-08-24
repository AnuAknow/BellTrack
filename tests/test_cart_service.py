from pathlib import Path

from app.database import Database
from app.models import CartStatus
from app.services import CartService


def test_list_seeded_carts(tmp_path: Path) -> None:
    database = Database(tmp_path / "test.sqlite3")
    database.initialize()
    service = CartService(database)

    carts = service.list_carts()

    assert [cart.cart_number for cart in carts] == [
        f"Cart {number:02d}" for number in range(1, 9)
    ]
    assert all(cart.status is CartStatus.AVAILABLE for cart in carts)
    assert all(cart.destination == "Lobby" for cart in carts)
