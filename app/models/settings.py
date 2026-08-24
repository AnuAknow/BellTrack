from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.models.enums import CartStatus


class Theme(StrEnum):
    SYSTEM = "system"
    LIGHT = "light"
    DARK = "dark"


class TableDensity(StrEnum):
    COMFORTABLE = "comfortable"
    COMPACT = "compact"


class QRErrorCorrection(StrEnum):
    LOW = "L"
    MEDIUM = "M"
    QUARTILE = "Q"
    HIGH = "H"


@dataclass(frozen=True, slots=True)
class BellTrackSettings:
    hotel_name: str = "Hotel"
    bell_desk_name: str = "Bell Desk"
    default_destination: str = "Lobby"
    timezone: str = "System timezone"
    default_cart_status: CartStatus = CartStatus.AVAILABLE
    default_cart_destination: str = "Lobby"
    room_number_pattern: str = r"^[A-Za-z0-9-]{1,10}$"
    preserve_cart_selection: bool = True
    qr_error_correction: QRErrorCorrection = QRErrorCorrection.QUARTILE
    label_width_mm: float = 50.0
    label_height_mm: float = 50.0
    include_cart_number: bool = True
    automatic_backup_enabled: bool = True
    backup_interval_hours: int = 24
    backup_retention_count: int = 14
    notification_interval_minutes: int = 15
    theme: Theme = Theme.SYSTEM
    table_density: TableDensity = TableDensity.COMFORTABLE
    large_text: bool = False


DEFAULT_SETTINGS = BellTrackSettings()
