from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QMessageBox

from app.database import CartRepository, Database, EmployeeRepository
from app.models import CartPurpose, CartStatus, TakenBy
from app.services import CartService
from app.ui import CartUpdateDialog, MainWindow


def setup_ui(tmp_path: Path) -> tuple[Database, CartService, int]:
    database = Database(tmp_path / "belltrack.db")
    database.initialize()
    employee_id = EmployeeRepository(database).create(
        "Alex", "bell_attendant", "staff", "pin-hash"
    )
    return database, CartService(database), employee_id


def combo_values(combo) -> list[str | None]:
    return [combo.itemData(index) for index in range(combo.count())]


def test_update_button_requires_one_selected_cart(tmp_path: Path, qtbot) -> None:
    _, service, _ = setup_ui(tmp_path)
    window = MainWindow(service)
    qtbot.addWidget(window)

    assert window.update_button.isEnabled() is False

    window.table.selectRow(0)

    assert window.update_button.isEnabled() is True
    assert window.selected_cart_id() == 1


def test_update_dialog_uses_domain_enums_and_current_values(
    tmp_path: Path, qtbot
) -> None:
    _, service, _ = setup_ui(tmp_path)
    cart = service.get_cart(1)
    dialog = CartUpdateDialog(service, cart, service.list_active_employees())
    qtbot.addWidget(dialog)

    assert combo_values(dialog.status_combo) == [value.value for value in CartStatus]
    assert combo_values(dialog.purpose_combo) == [None] + [
        value.value for value in CartPurpose
    ]
    assert combo_values(dialog.taken_by_combo) == [None] + [
        value.value for value in TakenBy
    ]
    assert dialog.status_combo.currentData() == CartStatus.AVAILABLE.value
    assert dialog.destination_edit.text() == "Lobby"


def test_dialog_save_updates_cart_and_accepts(tmp_path: Path, qtbot) -> None:
    database, service, _ = setup_ui(tmp_path)
    cart = service.get_cart(1)
    dialog = CartUpdateDialog(service, cart, service.list_active_employees())
    qtbot.addWidget(dialog)
    dialog.status_combo.setCurrentIndex(
        dialog.status_combo.findData(CartStatus.IN_USE.value)
    )
    dialog.current_floor_edit.setText("4")
    dialog.room_number_edit.setText("412")

    dialog.save()

    assert dialog.result() == QDialog.Accepted
    persisted = CartRepository(database).get(cart.id)
    assert persisted is not None
    assert persisted.status is CartStatus.IN_USE
    assert persisted.current_floor == "4"
    assert persisted.room_number == "412"


def test_dialog_cancel_does_not_update_cart(tmp_path: Path, qtbot) -> None:
    database, service, _ = setup_ui(tmp_path)
    cart = service.get_cart(1)
    dialog = CartUpdateDialog(service, cart, service.list_active_employees())
    qtbot.addWidget(dialog)
    dialog.status_combo.setCurrentIndex(
        dialog.status_combo.findData(CartStatus.MISSING.value)
    )

    dialog.reject()

    persisted = CartRepository(database).get(cart.id)
    assert persisted is not None and persisted.status is CartStatus.AVAILABLE


def test_failed_dialog_save_stays_open_and_shows_error(
    tmp_path: Path, qtbot, monkeypatch: pytest.MonkeyPatch
) -> None:
    database, service, _ = setup_ui(tmp_path)
    cart = service.get_cart(1)
    dialog = CartUpdateDialog(service, cart, service.list_active_employees())
    qtbot.addWidget(dialog)
    dialog.room_number_edit.setText("invalid room!")
    messages: list[str] = []
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda parent, title, message: messages.append(message),
    )

    dialog.save()

    assert dialog.result() == QDialog.Rejected
    assert messages and "Room number" in messages[0]
    persisted = CartRepository(database).get(cart.id)
    assert persisted is not None and persisted.room_number is None


def test_status_button_refreshes_all_carts_and_preserves_selection(
    tmp_path: Path, qtbot
) -> None:
    database, service, _ = setup_ui(tmp_path)
    window = MainWindow(service)
    qtbot.addWidget(window)
    window.table.selectRow(0)
    CartRepository(database).update_status(1, CartStatus.MAINTENANCE)

    qtbot.mouseClick(window.status_button, Qt.LeftButton)

    assert window.table.item(0, 2).text() == "Maintenance"
    assert window.selected_cart_id() == 1
    assert "Cart status refreshed at" in window.statusBar().currentMessage()


def test_update_opens_selected_cart_dialog(tmp_path: Path, qtbot) -> None:
    _, service, _ = setup_ui(tmp_path)
    window = MainWindow(service)
    qtbot.addWidget(window)
    captured: dict[str, object] = {}

    class FakeDialog:
        def __init__(self, cart_service, cart, employees, parent):
            captured["cart"] = cart
            captured["employees"] = employees

        def exec(self):
            return QDialog.Rejected

    window.update_dialog_type = FakeDialog
    window.table.selectRow(2)

    qtbot.mouseClick(window.update_button, Qt.LeftButton)

    assert captured["cart"].cart_number == "Cart 03"
    assert len(captured["employees"]) == 1


def test_ui_modules_contain_no_sql() -> None:
    ui_root = Path(__file__).parents[1] / "app" / "ui"
    sql_terms = ("SELECT ", "INSERT ", "UPDATE carts", "DELETE ", ".execute(")

    for module in ui_root.glob("*.py"):
        source = module.read_text(encoding="utf-8")
        assert not any(term in source for term in sql_terms), module
