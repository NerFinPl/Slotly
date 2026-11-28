"""Клавиатура раздела поддержки — кнопка-ссылка на аккаунт менеджера."""
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from ..config import Messages, Settings


def support_keyboard(settings: Settings, messages: Messages) -> InlineKeyboardMarkup:
    """Инлайн-кнопка, ведущая прямо в чат с менеджером.

    URL берётся из settings.yml (support.manager_link) — чтобы сменить
    менеджера, администратору достаточно поправить конфиг, без правок кода.
    """
    builder = InlineKeyboardBuilder()
    builder.button(text=messages.get("support.button_label"), url=str(settings.support.manager_link))
    builder.adjust(1)
    return builder.as_markup()