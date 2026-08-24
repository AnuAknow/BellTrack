from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.models import BellTrackError
from app.models import CartStatus
from app.services import CartService, SettingsService
from app.ui.cart_update_dialog import CartUpdateDialog
from app.ui.settings_dialog import SettingsDialog
from app.workers import NotificationWorker


class MainWindow(QMainWindow):
    def __init__(
        self, cart_service: CartService, settings_service: SettingsService | None = None
    ) -> None:
        super().__init__()
        self.cart_service = cart_service
        self.settings_service = settings_service or SettingsService(cart_service.database)
        self.update_dialog_type = CartUpdateDialog
        self.settings_dialog_type = SettingsDialog
        self.notification_worker = NotificationWorker(cart_service, self)
        self.notification_worker.carts_ready.connect(self._carts_ready)
        self.notification_worker.failed.connect(
            lambda _error: self.statusBar().showMessage(
                "Retrieval queue check will retry automatically"
            )
        )
        self.setWindowTitle("BellTrack v0.0.1")
        self.resize(900, 560)

        title = QLabel("Luggage Cart Overview")
        title.setStyleSheet("font-size: 24px; font-weight: 600;")

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Cart", "Location", "Status", "Updated"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.itemSelectionChanged.connect(self._update_button_state)

        self.update_button = QPushButton("Update")
        self.update_button.setEnabled(False)
        self.update_button.clicked.connect(self.open_update_dialog)

        self.status_button = QPushButton("Status")
        self.status_button.clicked.connect(lambda: self.refresh(show_status=True))

        self.settings_button = QPushButton("Settings")
        self.settings_button.clicked.connect(self.open_settings_dialog)

        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(self.update_button)
        buttons.addWidget(self.status_button)
        buttons.addWidget(self.settings_button)

        layout = QVBoxLayout()
        layout.addWidget(title)
        layout.addWidget(self.table)
        layout.addLayout(buttons)

        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)
        self.statusBar().showMessage("Local database ready")
        self.refresh()
        self.apply_settings(self.settings_service.get_settings())
        self.notification_worker.start()

    def selected_cart_id(self) -> int | None:
        selected_rows = self.table.selectionModel().selectedRows()
        if len(selected_rows) != 1:
            return None
        item = self.table.item(selected_rows[0].row(), 0)
        return None if item is None else item.data(Qt.UserRole)

    def _update_button_state(self) -> None:
        self.update_button.setEnabled(self.selected_cart_id() is not None)

    def refresh(self, *, show_status: bool = False) -> None:
        selected_cart_id = self.selected_cart_id()
        try:
            carts = self.cart_service.list_carts()
        except Exception:
            self.statusBar().showMessage("Unable to refresh cart status")
            QMessageBox.critical(
                self,
                "Unable to refresh",
                "BellTrack could not reload cart status. Please try again.",
            )
            return

        self.table.setRowCount(len(carts))
        for row_index, cart in enumerate(carts):
            location = cart.current_floor or cart.destination or "—"
            status_text = cart.status.value.replace("_", " ").title()
            values = (cart.cart_number, location, status_text, cart.updated_at)
            for column_index, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if cart.status is CartStatus.RETRIEVAL_NEEDED:
                    item.setBackground(QBrush(QColor("#ffe082")))
                    item.setForeground(QBrush(QColor("#202124")))
                if column_index == 0:
                    item.setData(Qt.UserRole, cart.id)
                self.table.setItem(row_index, column_index, item)
            if cart.id == selected_cart_id:
                self.table.selectRow(row_index)

        self._update_button_state()
        if show_status:
            refreshed_at = datetime.now().strftime("%I:%M:%S %p")
            self.statusBar().showMessage(f"Cart status refreshed at {refreshed_at}")

    def _carts_ready(self, cart_ids: list[int]) -> None:
        self.refresh()
        count = len(cart_ids)
        noun = "cart is" if count == 1 else "carts are"
        self.statusBar().showMessage(f"{count} {noun} ready for retrieval")

    def open_update_dialog(self) -> None:
        cart_id = self.selected_cart_id()
        if cart_id is None:
            QMessageBox.information(
                self, "Select a cart", "Select one cart before pressing Update."
            )
            return
        try:
            cart = self.cart_service.get_cart(cart_id)
            employees = self.cart_service.list_active_employees()
        except BellTrackError as error:
            QMessageBox.warning(self, "Unable to update cart", str(error))
            return
        except Exception:
            QMessageBox.critical(
                self,
                "Unable to update cart",
                "BellTrack could not load the cart update form. Please try again.",
            )
            return

        dialog = self.update_dialog_type(self.cart_service, cart, employees, self)
        if dialog.exec() == QDialog.Accepted:
            self.refresh(show_status=True)

    def open_settings_dialog(self) -> None:
        dialog = self.settings_dialog_type(self.settings_service, self)
        dialog.settings_applied.connect(self.apply_settings)
        dialog.exec()

    def apply_settings(self, settings) -> None:
        self.table.verticalHeader().setDefaultSectionSize(
            24 if settings.table_density.value == "compact" else 32
        )
        font = self.font()
        font.setPointSize(11 if settings.large_text else 9)
        self.setFont(font)
        if settings.theme.value == "dark":
            self.setStyleSheet(
                "QMainWindow, QDialog, QWidget { background: #20242b; color: #f4f4f4; } "
                "QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QListWidget, QTableWidget { "
                "background: #2c323c; color: #f4f4f4; border: 1px solid #596273; }"
            )
        elif settings.theme.value == "light":
            self.setStyleSheet(
                "QMainWindow, QDialog, QWidget { background: #fafafa; color: #202124; }"
            )
        else:
            self.setStyleSheet("")
