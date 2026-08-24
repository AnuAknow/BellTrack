from __future__ import annotations

from app.database import CartRepository, Database
from app.models import Cart


class CartService:
    def __init__(self, database: Database) -> None:
        self.repository = CartRepository(database)

    def list_carts(self) -> list[Cart]:
        return self.repository.list_all()
