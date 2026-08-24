class BellTrackError(Exception):
    """Base class for expected BellTrack domain errors."""


class CartNotFound(BellTrackError):
    pass


class EmployeeNotFound(BellTrackError):
    pass


class UnauthorizedOperation(BellTrackError):
    pass


class InvalidStateTransition(BellTrackError):
    pass


class InvalidRoomNumber(BellTrackError):
    pass


class InvalidQRPayload(BellTrackError):
    pass


class EmployeeLimitReached(BellTrackError):
    pass


class RetrievalConflict(BellTrackError):
    pass


class InvalidSettings(BellTrackError):
    pass
