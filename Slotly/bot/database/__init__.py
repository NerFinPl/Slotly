# bot/database/__init__.py
"""Публичный интерфейс пакета database."""
from .engine import get_session, init_db
from .exceptions import BookingNotFoundError, SlotAlreadyBookedError
from .models import Booking, BookingStatus, Client, PaymentMethod, PaymentStatus

__all__ = [
    "get_session",
    "init_db",
    "Booking",
    "BookingStatus",
    "Client",
    "PaymentMethod",
    "PaymentStatus",
    "SlotAlreadyBookedError",
    "BookingNotFoundError",
]