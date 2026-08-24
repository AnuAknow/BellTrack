from __future__ import annotations

from PySide6.QtCore import QObject, QTimer, Signal

from app.services import CartService


class NotificationWorker(QObject):
    carts_ready = Signal(list)
    failed = Signal(str)

    def __init__(
        self, cart_service: CartService, parent: QObject | None = None,
        *, check_interval_ms: int = 5_000,
    ) -> None:
        super().__init__(parent)
        self.cart_service = cart_service
        self.timer = QTimer(self)
        self.timer.setInterval(check_interval_ms)
        self.timer.timeout.connect(self.check_now)

    def start(self) -> None:
        self.check_now()
        self.timer.start()

    def stop(self) -> None:
        self.timer.stop()

    def check_now(self) -> None:
        try:
            cart_ids = self.cart_service.process_expired_assignments()
        except Exception as error:
            self.failed.emit(str(error))
            return
        if cart_ids:
            self.carts_ready.emit(cart_ids)
