"""Публичный интерфейс пакета бизнес-сервисов."""
from .slot_service import get_available_dates, get_available_times

__all__ = ["get_available_dates", "get_available_times"]