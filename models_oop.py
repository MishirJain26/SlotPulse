from abc import ABC, abstractmethod
from dataclasses import dataclass


class SlotPulseError(Exception):
    """Base domain error for SlotPulse."""

    def __init__(self, message: str, status_code: int = 400, code: str = "SLOTPULSE_ERROR"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class NotificationChannel(ABC):
    @abstractmethod
    def send(self, recipient_id: str, message: str) -> None:
        raise NotImplementedError


class InAppNotifier(NotificationChannel):
    def __init__(self):
        self.messages: list[tuple[str, str]] = []

    def send(self, recipient_id: str, message: str) -> None:
        self.messages.append((recipient_id, message))


@dataclass
class User:
    user_id: str
    email: str
    role: str
    bookings_7d: int = 0
    no_shows_30d: int = 0


class Student(User):
    def __init__(self, user_id: str, email: str, bookings_7d: int = 0, no_shows_30d: int = 0):
        super().__init__(user_id=user_id, email=email, role="student", bookings_7d=bookings_7d, no_shows_30d=no_shows_30d)


class Faculty(User):
    def __init__(self, user_id: str, email: str, bookings_7d: int = 0, no_shows_30d: int = 0):
        super().__init__(user_id=user_id, email=email, role="faculty", bookings_7d=bookings_7d, no_shows_30d=no_shows_30d)


class Admin(User):
    def __init__(self, user_id: str, email: str, bookings_7d: int = 0, no_shows_30d: int = 0):
        super().__init__(user_id=user_id, email=email, role="admin", bookings_7d=bookings_7d, no_shows_30d=no_shows_30d)
