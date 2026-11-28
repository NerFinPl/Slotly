"""Главное меню бота — обычная reply-клавиатура, видна пользователю всегда."""
from aiogram.types import ReplyKeyboardMarkup
from aiogram.utils.keyboard import ReplyKeyboardBuilder

from ..config import Messages


def main_menu_keyboard(messages: Messages) -> ReplyKeyboardMarkup:
    """Возвращает главное меню: Записаться / Мои записи / Поддержка."""
    builder = ReplyKeyboardBuilder()
    builder.button(text=messages.get("menu.book"))
    builder.button(text=messages.get("menu.my_bookings"))
    builder.button(text=messages.get("menu.support"))
    builder.adjust(2, 1)
    return builder.as_markup(resize_keyboard=True)