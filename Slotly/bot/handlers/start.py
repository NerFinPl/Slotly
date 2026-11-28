"""Хендлер команды /start и показа главного меню."""
from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from ..config import load_messages, load_settings
from ..database.engine import get_session
from ..database.repositories.client_repo import get_or_create_client
from ..keyboards.common_kb import main_menu_keyboard

router = Router(name="start")


@router.message(CommandStart())
async def handle_start(message: Message, state: FSMContext) -> None:
    """Приветствует пользователя, регистрирует его как клиента и показывает главное меню."""
    await state.clear()  # на случай, если пользователь перезапустил бота посреди диалога

    settings = load_settings()
    messages = load_messages()

    async with get_session() as session:
        await get_or_create_client(
            session,
            telegram_id=message.from_user.id,
            username=message.from_user.username,
            full_name=message.from_user.full_name,
        )

    greeting = messages.get("start.greeting", barbershop_name=settings.barbershop.name)
    await message.answer(greeting, reply_markup=main_menu_keyboard(messages))