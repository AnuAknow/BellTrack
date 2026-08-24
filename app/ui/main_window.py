from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHeaderView,
    QLabel,
    QMainWindow,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.services import CartService


class MainWindow(QMainWindow):
    def __init__(self, cart_service: CartService) -> None:
        super().__init__()
        self.cart_service = cart_service
        self.setWindowTitle("BellTrack v0.0.1")
        self.resize(900, 560)

        title = QLabel("Luggage Cart Overview")
        title.setStyleSheet("font-size: 24px; font-weight: 600;")

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Cart", "Location", "Status", "Updated"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)

        refresh_button = QPushButton("Refresh")
        refresh_button.clicked.connect(self.refresh)

        layout = QVBoxLayout()
        layout.addWidget(title)
        layout.addWidget(self.table)
        layout.addWidget(refresh_button, alignment=Qt.AlignRight)

        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)
        self.statusBar().showMessage("Local database ready")
        self.refresh()

    def refresh(self) -> None:
        carts = self.cart_service.list_carts()
        self.table.setRowCount(len(carts))
        for row_index, cart in enumerate(carts):
            location = cart.current_floor or cart.destination or "—"
            values = (cart.cart_number, location, cart.status.title(), cart.updated_at)
            for column_index, value in enumerate(values):
                self.table.setItem(row_index, column_index, QTableWidgetItem(value))
