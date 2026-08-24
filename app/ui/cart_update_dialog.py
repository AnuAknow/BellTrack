from __future__ import annotations

from enum import StrEnum
from typing import TypeVar

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QVBoxLayout,
)

from app.models import (
    BellTrackError,
    Cart,
    CartPurpose,
    CartStatus,
    CartUpdate,
    Employee,
    EmployeeNotFound,
    TakenBy,
)
from app.services import CartService

EnumType = TypeVar("EnumType", bound=StrEnum)


def enum_label(value: StrEnum) -> str:
    return value.value.replace("_", " ").title()


class CartUpdateDialog(QDialog):
    def __init__(
        self,
        cart_service: CartService,
        cart: Cart,
        employees: list[Employee],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.cart_service = cart_service
        self.cart = cart
        self.employees = employees
        self.updated_cart: Cart | None = None
        self.setWindowTitle("Update Cart")
        self.setMinimumWidth(480)

        self.actor_combo = QComboBox()
        self.status_combo = QComboBox()
        self.current_floor_edit = QLineEdit()
        self.room_number_edit = QLineEdit()
        self.purpose_combo = QComboBox()
        self.guest_name_edit = QLineEdit()
        self.guest_email_edit = QLineEdit()
        self.guest_phone_edit = QLineEdit()
        self.taken_by_combo = QComboBox()
        self.assigned_employee_combo = QComboBox()
        self.destination_edit = QLineEdit()
        self.notes_edit = QPlainTextEdit()
        self.notes_edit.setMaximumHeight(90)

        self._populate_employee_combo(self.actor_combo, allow_empty=False)
        self._populate_enum_combo(self.status_combo, CartStatus, allow_empty=False)
        self._populate_enum_combo(self.purpose_combo, CartPurpose, allow_empty=True)
        self._populate_enum_combo(self.taken_by_combo, TakenBy, allow_empty=True)
        self._populate_employee_combo(self.assigned_employee_combo, allow_empty=True)
        self._populate_current_values()

        form = QFormLayout()
        form.addRow("Updated by", self.actor_combo)
        form.addRow("Status", self.status_combo)
        form.addRow("Current floor", self.current_floor_edit)
        form.addRow("Room number", self.room_number_edit)
        form.addRow("Purpose", self.purpose_combo)
        form.addRow("Guest name", self.guest_name_edit)
        form.addRow("Guest email", self.guest_email_edit)
        form.addRow("Guest phone", self.guest_phone_edit)
        form.addRow("Taken by", self.taken_by_combo)
        form.addRow("Assigned employee", self.assigned_employee_combo)
        form.addRow("Destination", self.destination_edit)
        form.addRow("Notes", self.notes_edit)

        self.button_box = QDialogButtonBox(
            QDialogButtonBox.Save | QDialogButtonBox.Cancel
        )
        self.button_box.accepted.connect(self.save)
        self.button_box.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.button_box)

    @staticmethod
    def _populate_enum_combo(
        combo: QComboBox, enum_type: type[EnumType], *, allow_empty: bool
    ) -> None:
        if allow_empty:
            combo.addItem("—", None)
        for value in enum_type:
            combo.addItem(enum_label(value), value.value)

    def _populate_employee_combo(
        self, combo: QComboBox, *, allow_empty: bool
    ) -> None:
        if allow_empty:
            combo.addItem("—", None)
        for employee in self.employees:
            role = employee.role.replace("_", " ").title()
            combo.addItem(f"{employee.display_name} ({role})", employee.id)

    @staticmethod
    def _set_combo_data(combo: QComboBox, value: object) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _populate_current_values(self) -> None:
        self._set_combo_data(self.status_combo, self.cart.status.value)
        self.current_floor_edit.setText(self.cart.current_floor or "")
        self.room_number_edit.setText(self.cart.room_number or "")
        self._set_combo_data(
            self.purpose_combo,
            None if self.cart.purpose is None else self.cart.purpose.value,
        )
        self.guest_name_edit.setText(self.cart.guest_name or "")
        self.guest_email_edit.setText(self.cart.guest_email or "")
        self.guest_phone_edit.setText(self.cart.guest_phone or "")
        self._set_combo_data(
            self.taken_by_combo,
            None if self.cart.taken_by is None else self.cart.taken_by.value,
        )
        self._set_combo_data(
            self.assigned_employee_combo, self.cart.assigned_employee_id
        )
        self.destination_edit.setText(self.cart.destination or "")

    def _build_update(self) -> CartUpdate:
        actor_employee_id = self.actor_combo.currentData()
        if actor_employee_id is None:
            raise EmployeeNotFound("Add an active employee before updating carts.")

        purpose_value = self.purpose_combo.currentData()
        taken_by_value = self.taken_by_combo.currentData()
        return CartUpdate(
            cart_id=self.cart.id,
            actor_employee_id=int(actor_employee_id),
            status=CartStatus(self.status_combo.currentData()),
            current_floor=self.current_floor_edit.text(),
            room_number=self.room_number_edit.text(),
            purpose=None if purpose_value is None else CartPurpose(purpose_value),
            guest_name=self.guest_name_edit.text(),
            guest_email=self.guest_email_edit.text(),
            guest_phone=self.guest_phone_edit.text(),
            taken_by=None if taken_by_value is None else TakenBy(taken_by_value),
            assigned_employee_id=self.assigned_employee_combo.currentData(),
            destination=self.destination_edit.text(),
            notes=self.notes_edit.toPlainText(),
        )

    def save(self) -> None:
        try:
            self.updated_cart = self.cart_service.update_cart(self._build_update())
        except (BellTrackError, ValueError) as error:
            QMessageBox.warning(self, "Unable to update cart", str(error))
            return
        except Exception:
            QMessageBox.critical(
                self,
                "Unable to update cart",
                "BellTrack could not save this update. No changes were applied.",
            )
            return
        self.accept()
