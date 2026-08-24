from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import Qt

from app.database import (
    CartEventRepository, CartNotificationQueueRepository, CartRepository,
    Database, EmployeeRepository,
)
from app.models import CartStatus, CartUpdate, DEFAULT_SETTINGS
from app.services import CartService, SettingsService
from app.ui import MainWindow
from app.workers import NotificationWorker


def setup_queue(tmp_path: Path):
    database = Database(tmp_path / "belltrack.db")
    database.initialize()
    employee_id = EmployeeRepository(database).create(
        "Alex", "bell_attendant", "staff", "hash"
    )
    return database, CartService(database), employee_id


def assigned_update(employee_id: int, status=CartStatus.ASSIGNED) -> CartUpdate:
    return CartUpdate(
        cart_id=1, actor_employee_id=employee_id, status=status,
        destination="Room 412",
    )


def test_assigning_cart_creates_one_durable_queue_entry(tmp_path: Path) -> None:
    database, service, employee_id = setup_queue(tmp_path)
    service.update_cart(assigned_update(employee_id))
    queue = CartNotificationQueueRepository(database)
    entry = queue.get(1)
    assert entry is not None
    assert entry["interval_minutes"] == DEFAULT_SETTINGS.notification_interval_minutes

    service.update_cart(assigned_update(employee_id))

    assert queue.get(1)["due_at"] == entry["due_at"]


def test_expired_assignment_becomes_retrieval_needed_once(tmp_path: Path) -> None:
    database, service, employee_id = setup_queue(tmp_path)
    service.update_cart(assigned_update(employee_id))
    queue = CartNotificationQueueRepository(database)
    queue.reschedule(1, "2000-01-01 00:00:00")

    processed = service.process_expired_assignments(
        datetime(2026, 8, 23, tzinfo=timezone.utc)
    )

    assert processed == [1]
    assert CartRepository(database).get(1).status is CartStatus.RETRIEVAL_NEEDED
    assert queue.get(1) is None
    events = CartEventRepository(database).list_for_cart(1)
    assert events[-1].action == "retrieval_interval_expired"
    assert service.process_expired_assignments() == []


def test_leaving_assigned_status_removes_queue_entry(tmp_path: Path) -> None:
    database, service, employee_id = setup_queue(tmp_path)
    service.update_cart(assigned_update(employee_id))
    service.update_cart(assigned_update(employee_id, CartStatus.AVAILABLE))
    assert CartNotificationQueueRepository(database).get(1) is None


def test_notification_interval_is_configurable(tmp_path: Path) -> None:
    database, carts, employee_id = setup_queue(tmp_path)
    carts.update_cart(assigned_update(employee_id))
    manager_id = EmployeeRepository(database).create(
        "Morgan", "shift_manager", "manager", "hash"
    )
    settings = SettingsService(database)
    settings.save(
        replace(DEFAULT_SETTINGS, notification_interval_minutes=40), manager_id
    )
    assert settings.get_settings().notification_interval_minutes == 40
    queued = CartNotificationQueueRepository(database).get(1)
    assert queued["interval_minutes"] == 40
    queued_at = datetime.strptime(queued["queued_at"], "%Y-%m-%d %H:%M:%S")
    due_at = datetime.strptime(queued["due_at"], "%Y-%m-%d %H:%M:%S")
    assert (due_at - queued_at).total_seconds() == 40 * 60


def test_retrieval_needed_row_is_yellow(tmp_path: Path, qtbot) -> None:
    database, service, _ = setup_queue(tmp_path)
    CartRepository(database).update_status(1, CartStatus.RETRIEVAL_NEEDED)
    window = MainWindow(service, SettingsService(database))
    qtbot.addWidget(window)
    item = window.table.item(0, 0)
    assert item.background().color().name() == "#ffe082"
    assert window.table.item(0, 2).text() == "Retrieval Needed"


def test_internal_worker_emits_ready_cart_ids(qtbot) -> None:
    class ServiceStub:
        def process_expired_assignments(self):
            return [2, 4]

    worker = NotificationWorker(ServiceStub())
    with qtbot.waitSignal(worker.carts_ready) as signal:
        worker.check_now()
    assert signal.args == [[2, 4]]
