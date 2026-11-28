"""Хендлер кнопки 'Написать в поддержку' — показывает контакт менеджера."""
from aiogram import F, Router
from aiogram.types import Message

from ..config import load_messages, load_settings
from ..keyboards.support_kb import support_keyboard

router = Router(name="support")


@router.message(F.text == load_messages().get("menu.support"))
async def handle_support(message: Message) -> None:
    """Отправляет пользователю кнопку-ссылку на аккаунт менеджера поддержки."""
    settings = load_settings()
    messages = load_messages()

    await message.answer(messages.get("support.contact"), reply_markup=support_keyboard(settings, messages))