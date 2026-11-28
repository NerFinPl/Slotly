"""Клавиатуры раздела 'Мои записи': список, детали записи,
подтверждение отмены, выбор варианта опоздания.
"""
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from ..config import Messages, Settings
from ..database.models import Booking
from ..utils.datetime_utils import format_date_for_message
from .callback_data import (
    BookingActionCallback,
    CancelConfirmCallback,
    LateMinutesCallback,
    MyBookingActionCallback,
    MyBookingCallback,
)


def bookings_list_keyboard(bookings: list[Booking], settings: Settings, messages: Messages) -> InlineKeyboardMarkup:
    """Список активных записей клиента — по одной кнопке на запись."""
    builder = InlineKeyboardBuilder()
    for booking in bookings:
        master = settings.get_master(booking.master_id)
        label = (
            f"{master.name} — {format_date_for_message(booking.booking_date)} "
            f"{booking.booking_time.strftime('%H:%M')}"
        )
        builder.button(text=label, callback_data=MyBookingCallback(booking_id=booking.id))
    builder.adjust(1)
    return builder.as_markup()


def booking_detail_keyboard(messages: Messages, booking_id: int) -> InlineKeyboardMarkup:
    """Кнопки действий над конкретной записью: перенос, опоздание, отмена, назад к списку."""
    builder = InlineKeyboardBuilder()
    builder.button(
        text=messages.get("my_bookings.reschedule_button"),
        callback_data=MyBookingActionCallback(action="reschedule", booking_id=booking_id),
    )
    builder.button(
        text=messages.get("my_bookings.late_button"),
        callback_data=MyBookingActionCallback(action="late", booking_id=booking_id),
    )
    builder.button(
        text=messages.get("my_bookings.cancel_button"),
        callback_data=MyBookingActionCallback(action="cancel", booking_id=booking_id),
    )
    builder.button(
        text=messages.get("my_bookings.back_to_list"),
        callback_data=BookingActionCallback(action="my_bookings_refresh"),
    )
    builder.adjust(1)
    return builder.as_markup()


def cancel_confirm_keyboard(messages: Messages, booking_id: int) -> InlineKeyboardMarkup:
    """Да/Нет перед окончательной отменой записи."""
    builder = InlineKeyboardBuilder()
    builder.button(
        text=messages.get("my_bookings.cancel_yes"),
        callback_data=CancelConfirmCallback(booking_id=booking_id, confirm=True),
    )
    builder.button(
        text=messages.get("my_bookings.cancel_no"),
        callback_data=CancelConfirmCallback(booking_id=booking_id, confirm=False),
    )
    builder.adjust(2)
    return builder.as_markup()


def late_options_keyboard(settings: Settings, booking_id: int) -> InlineKeyboardMarkup:
    """Варианты опоздания — целиком берутся из settings.yml (late_options)."""
    builder = InlineKeyboardBuilder()
    for option in settings.late_options:
        builder.button(
            text=option.label,
            callback_data=LateMinutesCallback(booking_id=booking_id, minutes=option.minutes),
        )
    builder.adjust(2)
    return builder.as_markup()


def reschedule_confirm_keyboard(messages: Messages) -> InlineKeyboardMarkup:
    """Подтверждение/отмена переноса записи на выбранные дату и время."""
    builder = InlineKeyboardBuilder()
    builder.button(
        text=messages.get("my_bookings.reschedule_confirm_button"),
        callback_data=BookingActionCallback(action="reschedule_confirm"),
    )
    builder.button(text=messages.get("menu.cancel"), callback_data=BookingActionCallback(action="reschedule_cancel"))
    builder.adjust(1)
    return builder.as_markup()