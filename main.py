from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from app.database import Database
from app.services import CartService, SettingsService
from app.ui import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("BellTrack")
    app.setApplicationVersion("0.0.1")

    database = Database.default()
    database.initialize()
    window = MainWindow(CartService(database), SettingsService(database))
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
