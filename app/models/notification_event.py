from dataclasses import dataclass

from app.models.enums import NotificationType


@dataclass(frozen=True, slots=True)
class NotificationEvent:
    id: int
    cart_id: int
    notification_type: NotificationType
    guest_phone: str | None
    guest_email: str | None
    message: str
    delivery_status: str
    response: str | None
    created_at: str
    responded_at: str | None
