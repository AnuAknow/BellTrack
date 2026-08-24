from enum import StrEnum


class CartStatus(StrEnum):
    AVAILABLE = "available"
    ASSIGNED = "assigned"
    CHECK_IN = "check_in"
    CHECK_OUT = "check_out"
    EVENT = "event"
    STORAGE = "storage"
    IN_USE = "in_use"
    RETRIEVAL_NEEDED = "retrieval_needed"
    RETURNING = "returning"
    MAINTENANCE = "maintenance"
    MISSING = "missing"


class CartPurpose(StrEnum):
    CHECK_IN = "check_in"
    CHECK_OUT = "check_out"
    EVENT = "event"
    STORAGE = "storage"


class TakenBy(StrEnum):
    GUEST = "guest"
    FRONT_DESK = "front_desk"
    VALET = "valet"
    BELL_ATTENDANT = "bell_attendant"
    SHIFT_MANAGER = "shift_manager"


class RetrievalStatus(StrEnum):
    OPEN = "open"
    ASSIGNED = "assigned"
    RETURNING = "returning"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class NotificationType(StrEnum):
    CHECKOUT_CART_OFFER = "checkout_cart_offer"
    CART_RETRIEVAL_REQUEST = "cart_retrieval_request"
    CHECKOUT_REMINDER = "checkout_reminder"
