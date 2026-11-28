"""Клавиатуры для процесса бронирования."""
from datetime import date as date_type, time as time_type
from typing import List

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove
from aiogram.utils.keyboard import ReplyKeyboardBuilder

from ..config import Messages, Settings
from ..utils.datetime_utils import format_date_for_button
from .callback_data import (
    BookingActionCallback,
    DateCallback,
    MasterCallback,
    PaymentCallback,
    ServiceCallback,
    TimeCallback,
)

def phone_request_keyboard(messages: Messages) -> ReplyKeyboardMarkup:
    """Reply-клавиатура с кнопкой 'поделиться контактом' (это единственный
    способ передать номер через Telegram без ручного ввода) и запасным
    вариантом ручного ввода для тех, кто не хочет делиться сохранённым контактом.
    """
    builder = ReplyKeyboardBuilder()
    builder.button(text=messages.get("booking.share_phone_button"), request_contact=True)
    builder.button(text=messages.get("booking.enter_phone_manually_button"))
    builder.adjust(1)
    return builder.as_markup(resize_keyboard=True, one_time_keyboard=True)


def _back_button(messages: Messages, action: str) -> InlineKeyboardButton:
    """Собирает кнопку 'Назад' с нужным служебным действием."""
    return InlineKeyboardButton(
        text=messages.get("menu.back"),
        callback_data=BookingActionCallback(action=action).pack(),
    )


def _cancel_button(messages: Messages) -> InlineKeyboardButton:
    """Собирает кнопку 'Отмена', завершающую диалог бронирования."""
    return InlineKeyboardButton(
        text=messages.get("menu.cancel"),
        callback_data=BookingActionCallback(action="cancel").pack(),
    )


def masters_keyboard(settings: Settings, messages: Messages) -> InlineKeyboardMarkup:
    """Клавиатура выбора мастера."""
    builder = InlineKeyboardBuilder()
    for master in settings.masters:
        builder.button(text=master.name, callback_data=MasterCallback(master_id=master.id))
    builder.adjust(1)
    builder.row(_cancel_button(messages))
    return builder.as_markup()


def services_keyboard(settings: Settings, messages: Messages, master_id: int) -> InlineKeyboardMarkup:
    """Клавиатура выбора услуги — показывает только услуги выбранного мастера."""
    builder = InlineKeyboardBuilder()
    for service in settings.get_master_services(master_id):
        price = settings.format_price(service.price)
        text = messages.get("booking.service_button", service_name=service.name, price=price)
        builder.button(text=text, callback_data=ServiceCallback(service_id=service.id))
    builder.adjust(1)
    builder.row(_back_button(messages, "back_master"), _cancel_button(messages))
    return builder.as_markup()


def dates_keyboard(dates: List[date_type], messages: Messages) -> InlineKeyboardMarkup:
    """Клавиатура выбора даты."""
    builder = InlineKeyboardBuilder()
    for day in dates:
        builder.button(text=format_date_for_button(day), callback_data=DateCallback(date=day.isoformat()))
    builder.adjust(3)
    builder.row(_back_button(messages, "back_service"), _cancel_button(messages))
    return builder.as_markup()


def times_keyboard(times: List[time_type], messages: Messages) -> InlineKeyboardMarkup:
    """Клавиатура выбора времени."""
    builder = InlineKeyboardBuilder()
    for slot_time in times:
        formatted = slot_time.strftime("%H:%M")
        builder.button(text=formatted, callback_data=TimeCallback(time=formatted))
    builder.adjust(4)
    builder.row(_back_button(messages, "back_date"), _cancel_button(messages))
    return builder.as_markup()


def confirm_keyboard(messages: Messages, has_comment: bool) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    comment_label = (
        messages.get("booking.change_comment_button") if has_comment else messages.get("booking.leave_comment_button")
    )
    builder.button(text=comment_label, callback_data=BookingActionCallback(action="add_comment"))
    builder.button(text=messages.get("booking.change_phone_button"), callback_data=BookingActionCallback(action="change_phone"))
    builder.button(text=messages.get("booking.confirm_button"), callback_data=BookingActionCallback(action="confirm"))
    builder.adjust(1)
    builder.row(_back_button(messages, "back_time"), _cancel_button(messages))
    return builder.as_markup()


def payment_keyboard(settings: Settings) -> InlineKeyboardMarkup:
    """Клавиатура выбора способа оплаты."""
    builder = InlineKeyboardBuilder()
    builder.button(text=settings.payment.pay_now_label, callback_data=PaymentCallback(method="pay_now"))
    builder.button(text=settings.payment.pay_on_arrival_label, callback_data=PaymentCallback(method="pay_on_arrival"))
    builder.adjust(1)
    return builder.as_markup()

def payment_keyboard(settings: Settings) -> InlineKeyboardMarkup:
    """Клавиатура оплаты собирается динамически по включённым в конфиге провайдерам.

    - Если включён ровно один онлайн-провайдер — одна кнопка "Оплатить сейчас".
    - Если включены оба — показываем отдельную кнопку на каждый, с его названием.
    - "Оплата по приходу" показывается всегда.
    """
    builder = InlineKeyboardBuilder()
    enabled_providers = settings.payment.enabled_provider_names()

    if len(enabled_providers) == 1:
        builder.button(
            text=settings.payment.pay_now_label,
            callback_data=PaymentCallback(method="pay_now", provider=enabled_providers[0]),
        )
    else:
        for provider_name in enabled_providers:
            display_name = settings.payment.get_provider_display_name(provider_name)
            builder.button(
                text=f"💳 {display_name}",
                callback_data=PaymentCallback(method="pay_now", provider=provider_name),
            )

    builder.button(
        text=settings.payment.pay_on_arrival_label,
        callback_data=PaymentCallback(method="pay_on_arrival", provider="none"),
    )
    builder.adjust(1)
    return builder.as_markup()