from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QMessageBox,
    QPushButton, QSpinBox, QStackedWidget, QVBoxLayout, QWidget, QTableWidget,
    QTableWidgetItem, QHeaderView,
    QGridLayout,
)

from app.models import (
    BellTrackError, BellTrackSettings, CartStatus, QRErrorCorrection,
    TableDensity, Theme,
)
from app.services import SettingsService


CATEGORIES = (
    "General", "Mobile Access", "QR Labels", "Printing", "Employees",
    "Cart Operations", "Backup and Database", "Notifications", "Appearance",
    "Diagnostics",
)


class SettingsDialog(QDialog):
    settings_applied = Signal(object)

    def __init__(self, service: SettingsService, parent=None) -> None:
        super().__init__(parent)
        self.service = service
        self.current_settings = service.get_settings()
        self._loading = True
        self.setWindowTitle("BellTrack Settings")
        self.resize(820, 590)

        self.manager_combo = QComboBox()
        self.manager_combo.setObjectName("authorized_manager")
        for manager in service.list_active_managers():
            self.manager_combo.addItem(manager.display_name, manager.id)
        authorization = QFormLayout()
        authorization.addRow("Authorized manager", self.manager_combo)

        self.navigation = QListWidget()
        self.navigation.setObjectName("settings_categories")
        self.navigation.addItems(CATEGORIES)
        self.navigation.setFixedWidth(190)
        self.pages = QStackedWidget()
        self._build_pages()
        self.navigation.currentRowChanged.connect(self.pages.setCurrentIndex)

        content = QHBoxLayout()
        content.addWidget(self.navigation)
        content.addWidget(self.pages, 1)

        self.message = QLabel()
        self.message.setObjectName("settings_message")
        self.restore_button = QPushButton("Restore Defaults")
        self.restore_button.clicked.connect(self._restore_defaults)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.Save | QDialogButtonBox.Apply | QDialogButtonBox.Cancel
        )
        self.save_button = self.buttons.button(QDialogButtonBox.Save)
        self.apply_button = self.buttons.button(QDialogButtonBox.Apply)
        self.buttons.accepted.connect(self._save_and_close)
        self.buttons.rejected.connect(self.reject)
        self.apply_button.clicked.connect(self._apply)
        footer = QHBoxLayout()
        footer.addWidget(self.restore_button)
        footer.addStretch()
        footer.addWidget(self.buttons)

        layout = QVBoxLayout(self)
        layout.addLayout(authorization)
        layout.addLayout(content, 1)
        layout.addWidget(self.message)
        layout.addLayout(footer)
        self._load(self.current_settings)
        self.navigation.setCurrentRow(0)
        self._loading = False
        self._set_dirty(False)

    def _page(self, title: str) -> tuple[QWidget, QFormLayout]:
        page = QWidget()
        layout = QFormLayout(page)
        heading = QLabel(title)
        heading.setStyleSheet("font-size: 20px; font-weight: 600;")
        layout.addRow(heading)
        self.pages.addWidget(page)
        return page, layout

    def _build_pages(self) -> None:
        _, general = self._page("General")
        self.hotel_name = QLineEdit(); self.bell_desk_name = QLineEdit()
        self.default_destination = QLineEdit(); self.timezone = QComboBox()
        self.timezone.addItems(["System timezone", "America/Los_Angeles", "America/New_York", "UTC"])
        general.addRow("Hotel name", self.hotel_name); general.addRow("Bell desk name", self.bell_desk_name)
        general.addRow("Default destination", self.default_destination); general.addRow("Timezone", self.timezone)

        self._deferred_page("Mobile Access", "Mobile service configuration is planned for Prompt 7.")

        _, qr = self._page("QR Labels")
        output = QLineEdit("assets/qr"); output.setReadOnly(True)
        formats = QLineEdit("PNG, SVG"); formats.setReadOnly(True)
        self.qr_error = QComboBox(); self.qr_error.addItems([item.value for item in QRErrorCorrection])
        self.label_width = QDoubleSpinBox(); self.label_width.setRange(1, 500); self.label_width.setSuffix(" mm")
        self.label_height = QDoubleSpinBox(); self.label_height.setRange(1, 500); self.label_height.setSuffix(" mm")
        self.include_cart_number = QCheckBox("Print the cart number on each label")
        qr.addRow("Output directory", output); qr.addRow("Formats", formats); qr.addRow("Error correction", self.qr_error)
        qr.addRow("Label width", self.label_width); qr.addRow("Label height", self.label_height); qr.addRow(self.include_cart_number)

        self._deferred_page("Printing", "Printer selection and print templates are planned for Prompt 7.")
        self._build_employees_page()

        _, carts = self._page("Cart Operations")
        self.cart_status = QComboBox()
        for status in CartStatus: self.cart_status.addItem(status.value.replace("_", " ").title(), status)
        self.cart_destination = QLineEdit(); self.room_pattern = QLineEdit()
        self.preserve_selection = QCheckBox("Keep the selected cart after refresh")
        carts.addRow("Default status", self.cart_status); carts.addRow("Default destination", self.cart_destination)
        carts.addRow("Room-number pattern", self.room_pattern); carts.addRow(self.preserve_selection)

        _, backup = self._page("Backup and Database")
        self.backup_enabled = QCheckBox("Enable automatic local backups")
        self.backup_interval = QSpinBox(); self.backup_interval.setRange(1, 168); self.backup_interval.setSuffix(" hours")
        self.backup_retention = QSpinBox(); self.backup_retention.setRange(1, 100); self.backup_retention.setSuffix(" copies")
        database_path = QLineEdit(str(self.service.database.path)); database_path.setReadOnly(True)
        backup.addRow(self.backup_enabled); backup.addRow("Backup interval", self.backup_interval)
        backup.addRow("Retention", self.backup_retention); backup.addRow("Database", database_path)

        _, notifications = self._page("Notifications")
        self.notification_interval = QComboBox()
        for minutes in (5, 10, 15, 20, 30, 40):
            self.notification_interval.addItem(f"{minutes} minutes", minutes)
        explanation = QLabel(
            "Assigned carts enter the retrieval queue. When this interval expires, "
            "BellTrack marks the cart ready for retrieval."
        )
        explanation.setWordWrap(True)
        notifications.addRow("Retrieval interval", self.notification_interval)
        notifications.addRow(explanation)

        _, appearance = self._page("Appearance")
        self.theme = QComboBox(); self.theme.addItems([item.value.title() for item in Theme])
        self.density = QComboBox(); self.density.addItems([item.value.title() for item in TableDensity])
        self.large_text = QCheckBox("Use larger application text")
        appearance.addRow("Theme", self.theme); appearance.addRow("Table density", self.density); appearance.addRow(self.large_text)

        _, diagnostics = self._page("Diagnostics")
        for name, value in self.service.diagnostics().items():
            field = QLineEdit(value); field.setReadOnly(True); diagnostics.addRow(name, field)

        editable_widgets = (
            self.hotel_name, self.bell_desk_name, self.default_destination,
            self.timezone, self.qr_error, self.label_width, self.label_height,
            self.include_cart_number, self.cart_status, self.cart_destination,
            self.room_pattern, self.preserve_selection, self.backup_enabled,
            self.backup_interval, self.backup_retention, self.theme, self.density,
            self.large_text, self.notification_interval,
        )
        for widget in editable_widgets:
            if isinstance(widget, QLineEdit): widget.textChanged.connect(self._mark_dirty)
            elif isinstance(widget, QComboBox): widget.currentIndexChanged.connect(self._mark_dirty)
            elif isinstance(widget, (QSpinBox, QDoubleSpinBox)): widget.valueChanged.connect(self._mark_dirty)
            elif isinstance(widget, QCheckBox): widget.toggled.connect(self._mark_dirty)
        self.manager_combo.currentIndexChanged.connect(
            lambda: self._set_dirty(self.values() != self.current_settings)
        )
        self.navigation.currentRowChanged.connect(
            lambda: self._set_dirty(self.values() != self.current_settings)
        )

    def _build_employees_page(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        heading = QLabel("Employees")
        heading.setStyleSheet("font-size: 20px; font-weight: 600;")
        layout.addWidget(heading)
        self.employee_table = QTableWidget(0, 7)
        self.employee_table.setHorizontalHeaderLabels(
            ["ID", "First", "Last", "Permission", "Position", "Active", "Date"]
        )
        self.employee_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.employee_table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.employee_table)

        form = QGridLayout()
        self.employee_first = QLineEdit(); self.employee_first.setPlaceholderText("First")
        self.employee_last = QLineEdit(); self.employee_last.setPlaceholderText("Last")
        self.employee_permission = QComboBox()
        self.employee_permission.addItem("Staff", "staff")
        self.employee_permission.addItem("Manager", "manager")
        self.employee_position = QComboBox()
        for value in ("front_desk", "valet", "bell_attendant", "shift_manager"):
            self.employee_position.addItem(value.replace("_", " ").title(), value)
        self.employee_pin = QLineEdit(); self.employee_pin.setPlaceholderText("PIN")
        self.employee_pin.setEchoMode(QLineEdit.Password)
        self.employee_pin_confirm = QLineEdit()
        self.employee_pin_confirm.setPlaceholderText("Confirm PIN")
        self.employee_pin_confirm.setEchoMode(QLineEdit.Password)
        self.employee_active = QCheckBox("Active"); self.employee_active.setChecked(True)
        self.add_employee_button = QPushButton("Add Employee")
        self.add_employee_button.clicked.connect(self._add_employee)
        for column, (label, widget) in enumerate((
            ("First", self.employee_first), ("Last", self.employee_last),
            ("Permission", self.employee_permission), ("Position", self.employee_position),
        )):
            form.addWidget(QLabel(label), 0, column)
            form.addWidget(widget, 1, column)
        form.addWidget(QLabel("PIN (4–8 digits)"), 2, 0)
        form.addWidget(self.employee_pin, 3, 0)
        form.addWidget(QLabel("Confirm PIN"), 2, 1)
        form.addWidget(self.employee_pin_confirm, 3, 1)
        form.addWidget(self.employee_active, 3, 2)
        form.addWidget(self.add_employee_button, 3, 3)
        layout.addLayout(form)
        self.pages.addWidget(page)
        self._refresh_employees()

    def _refresh_employees(self) -> None:
        employees = self.service.list_employees()
        self.employee_table.setRowCount(len(employees))
        for row, employee in enumerate(employees):
            values = (
                employee.id, employee.first_name, employee.last_name,
                employee.access_level.replace("_", " ").title(),
                employee.role.replace("_", " ").title(),
                "Yes" if employee.active else "No", employee.created_at,
            )
            for column, value in enumerate(values):
                self.employee_table.setItem(row, column, QTableWidgetItem(str(value)))
        self.add_employee_button.setEnabled(
            not employees or self.manager_combo.currentData() is not None
        )

    def _add_employee(self) -> None:
        try:
            employee = self.service.create_employee(
                self.employee_first.text(), self.employee_last.text(),
                self.employee_permission.currentData(), self.employee_position.currentData(),
                self.employee_pin.text(), self.employee_pin_confirm.text(),
                self.employee_active.isChecked(),
                self.manager_combo.currentData(),
            )
        except BellTrackError as error:
            QMessageBox.warning(self, "Employee not added", str(error))
            return
        self.employee_first.clear(); self.employee_last.clear()
        self.employee_pin.clear(); self.employee_pin_confirm.clear()
        self._refresh_employees()
        if employee.access_level == "manager":
            self.manager_combo.addItem(employee.display_name, employee.id)
            self.manager_combo.setCurrentIndex(self.manager_combo.count() - 1)
        self.message.setText(f"Employee ID {employee.id} created.")

    def _deferred_page(self, title: str, text: str) -> None:
        _, layout = self._page(title)
        note = QLabel(text); note.setWordWrap(True); note.setEnabled(False); layout.addRow(note)

    def _load(self, settings: BellTrackSettings) -> None:
        loading = self._loading; self._loading = True
        self.hotel_name.setText(settings.hotel_name); self.bell_desk_name.setText(settings.bell_desk_name)
        self.default_destination.setText(settings.default_destination); self.timezone.setCurrentText(settings.timezone)
        self.qr_error.setCurrentText(settings.qr_error_correction.value)
        self.label_width.setValue(settings.label_width_mm); self.label_height.setValue(settings.label_height_mm)
        self.include_cart_number.setChecked(settings.include_cart_number)
        self.cart_status.setCurrentIndex(self.cart_status.findData(settings.default_cart_status))
        self.cart_destination.setText(settings.default_cart_destination); self.room_pattern.setText(settings.room_number_pattern)
        self.preserve_selection.setChecked(settings.preserve_cart_selection)
        self.backup_enabled.setChecked(settings.automatic_backup_enabled)
        self.backup_interval.setValue(settings.backup_interval_hours); self.backup_retention.setValue(settings.backup_retention_count)
        self.notification_interval.setCurrentIndex(
            self.notification_interval.findData(settings.notification_interval_minutes)
        )
        self.theme.setCurrentText(settings.theme.value.title()); self.density.setCurrentText(settings.table_density.value.title())
        self.large_text.setChecked(settings.large_text); self._loading = loading

    def values(self) -> BellTrackSettings:
        return BellTrackSettings(
            hotel_name=self.hotel_name.text(), bell_desk_name=self.bell_desk_name.text(),
            default_destination=self.default_destination.text(), timezone=self.timezone.currentText(),
            default_cart_status=CartStatus(self.cart_status.currentData()), default_cart_destination=self.cart_destination.text(),
            room_number_pattern=self.room_pattern.text(), preserve_cart_selection=self.preserve_selection.isChecked(),
            qr_error_correction=QRErrorCorrection(self.qr_error.currentText()), label_width_mm=self.label_width.value(),
            label_height_mm=self.label_height.value(), include_cart_number=self.include_cart_number.isChecked(),
            automatic_backup_enabled=self.backup_enabled.isChecked(), backup_interval_hours=self.backup_interval.value(),
            backup_retention_count=self.backup_retention.value(), theme=Theme(self.theme.currentText().lower()),
            notification_interval_minutes=self.notification_interval.currentData(),
            table_density=TableDensity(self.density.currentText().lower()), large_text=self.large_text.isChecked(),
        )

    def _mark_dirty(self, *_args) -> None:
        if not self._loading: self._set_dirty(True)

    def _set_dirty(self, dirty: bool) -> None:
        authorized = self.manager_combo.currentData() is not None
        self.save_button.setEnabled(dirty and authorized); self.apply_button.setEnabled(dirty and authorized)
        self.restore_button.setEnabled(self._current_category() in {
            "General", "QR Labels", "Cart Operations", "Backup and Database",
            "Notifications", "Appearance",
        })

    def _current_category(self) -> str:
        item = self.navigation.currentItem()
        return "" if item is None else item.text()

    def _apply(self) -> bool:
        manager_id = self.manager_combo.currentData()
        if manager_id is None: return False
        try:
            self.current_settings = self.service.save(self.values(), manager_id)
        except BellTrackError as error:
            QMessageBox.warning(self, "Settings not saved", str(error)); return False
        self._load(self.current_settings); self._set_dirty(False)
        self.message.setText("Settings saved."); self.settings_applied.emit(self.current_settings)
        return True

    def _save_and_close(self) -> None:
        if self._apply(): self.accept()

    def _restore_defaults(self) -> None:
        restored = self.service.restore_category(self.values(), self._current_category())
        self._load(restored); self._set_dirty(True); self.message.setText("Defaults loaded. Save or Apply to persist them.")
