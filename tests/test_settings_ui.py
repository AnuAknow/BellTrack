from pathlib import Path

from PySide6.QtWidgets import QDialogButtonBox

from app.database import Database, EmployeeRepository
from app.services import CartService, SettingsService
from app.ui import MainWindow, SettingsDialog
from app.ui.settings_dialog import CATEGORIES


def setup_ui(tmp_path: Path, *, manager: bool = True):
    database = Database(tmp_path / "belltrack.db")
    database.initialize()
    if manager:
        EmployeeRepository(database).create(
            "Morgan", "shift_manager", "manager", "hash"
        )
    return database, SettingsService(database)


def test_main_window_has_settings_button(tmp_path: Path, qtbot) -> None:
    database, settings = setup_ui(tmp_path)
    window = MainWindow(CartService(database), settings)
    qtbot.addWidget(window)
    assert window.settings_button.text() == "Settings"


def test_dialog_has_all_categories_and_read_only_diagnostics(tmp_path: Path, qtbot) -> None:
    _, service = setup_ui(tmp_path)
    dialog = SettingsDialog(service)
    qtbot.addWidget(dialog)
    assert [dialog.navigation.item(i).text() for i in range(dialog.navigation.count())] == list(CATEGORIES)
    dialog.navigation.setCurrentRow(CATEGORIES.index("Diagnostics"))
    assert dialog.pages.currentIndex() == CATEGORIES.index("Diagnostics")


def test_opening_and_cancelling_does_not_write(tmp_path: Path, qtbot) -> None:
    _, service = setup_ui(tmp_path)
    before = service.get_settings()
    dialog = SettingsDialog(service)
    qtbot.addWidget(dialog)
    dialog.hotel_name.setText("Not persisted")
    dialog.reject()
    assert service.get_settings() == before


def test_no_manager_disables_save_and_apply(tmp_path: Path, qtbot) -> None:
    _, service = setup_ui(tmp_path, manager=False)
    dialog = SettingsDialog(service)
    qtbot.addWidget(dialog)
    dialog.hotel_name.setText("Changed")
    assert not dialog.buttons.button(QDialogButtonBox.Save).isEnabled()
    assert not dialog.buttons.button(QDialogButtonBox.Apply).isEnabled()


def test_apply_persists_and_keeps_dialog_open(tmp_path: Path, qtbot) -> None:
    _, service = setup_ui(tmp_path)
    dialog = SettingsDialog(service)
    qtbot.addWidget(dialog)
    dialog.hotel_name.setText("Harbor Hotel")
    dialog.apply_button.click()
    assert service.get_settings().hotel_name == "Harbor Hotel"
    assert dialog.result() == 0
    assert not dialog.apply_button.isEnabled()


def test_employee_page_has_required_columns_and_generates_id(tmp_path: Path, qtbot) -> None:
    _, service = setup_ui(tmp_path, manager=False)
    dialog = SettingsDialog(service)
    qtbot.addWidget(dialog)
    headers = [
        dialog.employee_table.horizontalHeaderItem(column).text()
        for column in range(dialog.employee_table.columnCount())
    ]
    assert headers == [
        "ID", "First", "Last", "Permission", "Position", "Active", "Date"
    ]
    dialog.employee_first.setText("Morgan")
    dialog.employee_last.setText("Lee")
    dialog.employee_permission.setCurrentIndex(1)
    dialog.employee_position.setCurrentIndex(3)
    dialog.employee_pin.setText("2468")
    dialog.employee_pin_confirm.setText("2468")
    dialog.add_employee_button.click()
    assert dialog.employee_table.rowCount() == 1
    assert dialog.employee_table.item(0, 0).text() == "1"
    assert dialog.employee_table.item(0, 1).text() == "Morgan"
    assert dialog.employee_table.item(0, 2).text() == "Lee"


def test_notification_page_has_supported_intervals(tmp_path: Path, qtbot) -> None:
    _, service = setup_ui(tmp_path)
    dialog = SettingsDialog(service)
    qtbot.addWidget(dialog)
    values = [
        dialog.notification_interval.itemData(index)
        for index in range(dialog.notification_interval.count())
    ]
    assert values == [5, 10, 15, 20, 30, 40]
    assert dialog.notification_interval.currentData() == 15
