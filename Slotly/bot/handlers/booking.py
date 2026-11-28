"""Хендлеры процесса бронирования: мастер → услуга → дата → время →
комментарий (опционально) → подтверждение → способ оплаты.
"""
from datetime import date as date_type, datetime

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from ..config import load_messages, load_settings
from ..database.engine import get_session
from ..database.exceptions import SlotAlreadyBookedError
from ..database.models import PaymentMethod
from ..database.repositories.booking_repo import create_booking, get_booking
from ..database.repositories.client_repo import get_or_create_client
from ..keyboards.booking_kb import (
    confirm_keyboard,
    dates_keyboard,
    masters_keyboard,
    payment_keyboard,
    services_keyboard,
    times_keyboard,
)
from ..keyboards.callback_data import (
    BookingActionCallback,
    DateCallback,
    MasterCallback,
    PaymentCallback,
    ServiceCallback,
    TimeCallback,
)
from ..keyboards.common_kb import main_menu_keyboard
from ..services.slot_service import get_available_dates, get_available_times
from ..states.booking_states import BookingStates
from ..utils.datetime_utils import format_date_for_message
from ..database.repositories.client_repo import get_client_by_id, update_phone
from ..database.repositories.payment_repo import create_payment_record
from ..keyboards.booking_kb import phone_request_keyboard  # + остальные уже импортированные
from ..payments.registry import build_enabled_providers
from ..utils.phone_utils import normalize_phone
from aiogram.types import ReplyKeyboardRemove

router = Router(name="booking")


# ---------------------------------------------------------------------------
# Шаг 1: кнопка "Записаться" из главного меню -> список мастеров
# ---------------------------------------------------------------------------

@router.message(F.text == load_messages().get("menu.book"))
async def start_booking(message: Message, state: FSMContext) -> None:
    """Запускает диалог бронирования: показывает список мастеров."""
    settings = load_settings()
    messages = load_messages()

    async with get_session() as session:
        client = await get_or_create_client(
            session,
            telegram_id=message.from_user.id,
            username=message.from_user.username,
            full_name=message.from_user.full_name,
        )

    # client_id нужен только в самом конце, при создании записи в create_booking().
    await state.update_data(client_id=client.id)
    await state.set_state(BookingStates.choosing_master)

    await message.answer(
        messages.get("booking.choose_master"),
        reply_markup=masters_keyboard(settings, messages),
    )


# ---------------------------------------------------------------------------
# Шаг 2: выбор мастера -> список его услуг
# ---------------------------------------------------------------------------

@router.callback_query(BookingStates.choosing_master, MasterCallback.filter())
async def choose_master(callback: CallbackQuery, callback_data: MasterCallback, state: FSMContext) -> None:
    settings = load_settings()
    messages = load_messages()
    master = settings.get_master(callback_data.master_id)

    await state.update_data(master_id=master.id)
    await state.set_state(BookingStates.choosing_service)

    await callback.message.edit_text(
        messages.get("booking.choose_service", master_name=master.name),
        reply_markup=services_keyboard(settings, messages, master.id),
    )
    await callback.answer()


# ---------------------------------------------------------------------------
# Шаг 3: выбор услуги -> доступные даты
# ---------------------------------------------------------------------------

@router.callback_query(BookingStates.choosing_service, ServiceCallback.filter())
async def choose_service(callback: CallbackQuery, callback_data: ServiceCallback, state: FSMContext) -> None:
    settings = load_settings()
    messages = load_messages()

    await state.update_data(service_id=callback_data.service_id)
    await state.set_state(BookingStates.choosing_date)

    await callback.message.edit_text(
        messages.get("booking.choose_date"),
        reply_markup=dates_keyboard(get_available_dates(settings), messages),
    )
    await callback.answer()


# ---------------------------------------------------------------------------
# Шаг 4: выбор даты -> доступное время
# ---------------------------------------------------------------------------

@router.callback_query(BookingStates.choosing_date, DateCallback.filter())
async def choose_date(callback: CallbackQuery, callback_data: DateCallback, state: FSMContext) -> None:
    settings = load_settings()
    messages = load_messages()
    data = await state.get_data()

    target_date = date_type.fromisoformat(callback_data.date)
    master = settings.get_master(data["master_id"])

    async with get_session() as session:
        available_times = await get_available_times(
            session, settings, master.id, data["service_id"], target_date
        )

    if not available_times:
        await callback.message.edit_text(
            messages.get("booking.no_slots", master_name=master.name),
            reply_markup=dates_keyboard(get_available_dates(settings), messages),
        )
        await callback.answer()
        return

    await state.update_data(booking_date=callback_data.date)
    await state.set_state(BookingStates.choosing_time)

    await callback.message.edit_text(
        messages.get("booking.choose_time", master_name=master.name, date=format_date_for_message(target_date)),
        reply_markup=times_keyboard(available_times, messages),
    )
    await callback.answer()


# ---------------------------------------------------------------------------
# Шаг 5: выбор времени -> экран подтверждения
# ---------------------------------------------------------------------------

@router.callback_query(BookingStates.choosing_time, TimeCallback.filter())
async def choose_time(callback: CallbackQuery, callback_data: TimeCallback, state: FSMContext) -> None:
    await state.update_data(booking_time=callback_data.time, comment=None)
    await state.set_state(BookingStates.confirming)
    await _render_confirm_screen(callback, state)
    await callback.answer()


async def _render_confirm_screen(callback: CallbackQuery, state: FSMContext) -> None:
    settings = load_settings()
    messages = load_messages()
    data = await state.get_data()

    master = settings.get_master(data["master_id"])
    service = settings.get_service(data["service_id"])
    target_date = date_type.fromisoformat(data["booking_date"])
    comment = data.get("comment")

    summary = messages.get(
        "booking.confirm_summary",
        master_name=master.name,
        service_name=service.name,
        price=settings.format_price(service.price),
        date=format_date_for_message(target_date),
        time=data["booking_time"],
        phone=data.get("phone"),
        comment=comment or messages.get("booking.no_comment_placeholder"),
    )
    await callback.message.edit_text(summary, reply_markup=confirm_keyboard(messages, has_comment=bool(comment)))


@router.callback_query(BookingStates.confirming, BookingActionCallback.filter(F.action == "add_comment"))
async def request_comment(callback: CallbackQuery, state: FSMContext) -> None:
    messages = load_messages()
    await state.set_state(BookingStates.entering_comment)
    await callback.message.edit_text(messages.get("booking.comment_prompt"))
    await callback.answer()


@router.message(BookingStates.entering_comment)
async def save_comment(message: Message, state: FSMContext) -> None:
    """Сохраняет текст комментария и показывает обновлённый экран подтверждения."""
    settings = load_settings()
    messages = load_messages()

    await state.update_data(comment=message.text)
    await state.set_state(BookingStates.confirming)
    data = await state.get_data()

    master = settings.get_master(data["master_id"])
    service = settings.get_service(data["service_id"])
    target_date = date_type.fromisoformat(data["booking_date"])

    summary = messages.get(
        "booking.confirm_summary",
        master_name=master.name,
        service_name=service.name,
        price=settings.format_price(service.price),
        date=format_date_for_message(target_date),
        time=data["booking_time"],
        comment=message.text,
    )
    # После пришедшего текстового сообщения редактировать старое inline-сообщение
    # нельзя — отправляем резюме новым сообщением.
    await message.answer(summary, reply_markup=confirm_keyboard(messages, has_comment=True))


# ---------------------------------------------------------------------------
# Шаг 6: подтверждение -> финальная проверка слота и создание записи
# ---------------------------------------------------------------------------

@router.callback_query(BookingStates.confirming, BookingActionCallback.filter(F.action == "confirm"))
async def confirm_booking(callback: CallbackQuery, state: FSMContext) -> None:
    settings = load_settings()
    messages = load_messages()
    data = await state.get_data()

    service = settings.get_service(data["service_id"])
    target_date = date_type.fromisoformat(data["booking_date"])
    target_time = datetime.strptime(data["booking_time"], "%H:%M").time()

    async with get_session() as session:
        try:
            booking = await create_booking(
                session,
                client_id=data["client_id"],
                master_id=data["master_id"],
                service_id=service.id,
                booking_date=target_date,
                booking_time=target_time,
                duration_minutes=service.duration_minutes,
                price=service.price,
                comment=data.get("comment"),
            )
        except SlotAlreadyBookedError:
            available_times = await get_available_times(session, settings, data["master_id"], service.id, target_date)
            await state.set_state(BookingStates.choosing_time)
            await callback.message.edit_text(messages.get("booking.slot_taken"), reply_markup=times_keyboard(available_times, messages))
            await callback.answer()
            return

    await state.update_data(booking_id=booking.id)

    enabled_providers = settings.payment.enabled_provider_names()
    if not enabled_providers:
        # Онлайн-оплата нигде не включена в конфиге — сразу фиксируем "оплата по приходу".
        async with get_session() as session:
            booking = await get_booking(session, booking.id, data["client_id"])
            booking.payment_method = PaymentMethod.PAY_ON_ARRIVAL
            await session.commit()
        await _finish_booking(callback, state, messages.get("payment.chosen_on_arrival"))
        await callback.answer()
        return

    await state.set_state(BookingStates.choosing_payment)
    await callback.message.edit_text(messages.get("payment.choose_method"), reply_markup=payment_keyboard(settings))
    await callback.answer()


# ---------------------------------------------------------------------------
# Шаг 7: выбор способа оплаты -> финальное сообщение об успехе
# ---------------------------------------------------------------------------

@router.callback_query(BookingStates.choosing_payment, PaymentCallback.filter())
async def choose_payment(callback: CallbackQuery, callback_data: PaymentCallback, state: FSMContext) -> None:
    settings = load_settings()
    messages = load_messages()
    data = await state.get_data()

    if callback_data.method == "pay_on_arrival":
        async with get_session() as session:
            booking = await get_booking(session, data["booking_id"], data["client_id"])
            booking.payment_method = PaymentMethod.PAY_ON_ARRIVAL
            await session.commit()
        await _finish_booking(callback, state, messages.get("payment.chosen_on_arrival"))
        await callback.answer()
        return

    # Онлайн-оплата: создаём платёж у выбранного провайдера и отдаём ссылку.
    service = settings.get_service(data["service_id"])
    providers = build_enabled_providers(settings)
    provider = providers[callback_data.provider]

    async with get_session() as session:
        booking = await get_booking(session, data["booking_id"], data["client_id"])
        booking.payment_method = PaymentMethod.PAY_NOW
        await session.commit()

        created = await provider.create_payment(
            amount_minor_units=service.price * 100,
            currency=settings.payment.currency,
            description=f"{settings.barbershop.name}: {service.name}",
            order_id=str(booking.id),
        )
        await create_payment_record(
            session, booking.id, callback_data.provider, created.external_id,
            service.price * 100, settings.payment.currency, created.confirmation_url,
        )

    await callback.message.edit_text(messages.get("payment.pay_link", url=created.confirmation_url))
    await callback.message.answer(messages.get("menu.what_next"), reply_markup=main_menu_keyboard(messages))
    await state.clear()
    await callback.answer()


async def _finish_booking(callback: CallbackQuery, state: FSMContext, payment_note: str) -> None:
    """Общий финал: показать сообщение об успехе и очистить состояние диалога."""
    settings = load_settings()
    messages = load_messages()
    data = await state.get_data()

    master = settings.get_master(data["master_id"])
    service = settings.get_service(data["service_id"])
    target_date = date_type.fromisoformat(data["booking_date"])

    success_text = messages.get(
        "booking.success",
        master_name=master.name,
        service_name=service.name,
        price=settings.format_price(service.price),
        date=format_date_for_message(target_date),
        time=data["booking_time"],
    )
    await callback.message.edit_text(f"{success_text}\n\n{payment_note}")
    await callback.message.answer(messages.get("menu.what_next"), reply_markup=main_menu_keyboard(messages))
    await state.clear()


# ---------------------------------------------------------------------------
# Навигация "назад" и отмена бронирования на любом шаге
# ---------------------------------------------------------------------------

@router.callback_query(BookingActionCallback.filter(F.action == "cancel"))
async def cancel_booking_flow(callback: CallbackQuery, state: FSMContext) -> None:
    messages = load_messages()
    await state.clear()
    await callback.message.edit_text(messages.get("menu.cancel"))
    await callback.message.answer(messages.get("menu.what_next"), reply_markup=main_menu_keyboard(messages))
    await callback.answer()


@router.callback_query(BookingActionCallback.filter(F.action == "back_master"))
async def back_to_master(callback: CallbackQuery, state: FSMContext) -> None:
    settings = load_settings()
    messages = load_messages()
    await state.set_state(BookingStates.choosing_master)
    await callback.message.edit_text(
        messages.get("booking.choose_master"), reply_markup=masters_keyboard(settings, messages)
    )
    await callback.answer()


@router.callback_query(BookingActionCallback.filter(F.action == "back_service"))
async def back_to_service(callback: CallbackQuery, state: FSMContext) -> None:
    settings = load_settings()
    messages = load_messages()
    data = await state.get_data()
    master = settings.get_master(data["master_id"])

    await state.set_state(BookingStates.choosing_service)
    await callback.message.edit_text(
        messages.get("booking.choose_service", master_name=master.name),
        reply_markup=services_keyboard(settings, messages, master.id),
    )
    await callback.answer()


@router.callback_query(BookingActionCallback.filter(F.action == "back_date"))
async def back_to_date(callback: CallbackQuery, state: FSMContext) -> None:
    settings = load_settings()
    messages = load_messages()
    await state.set_state(BookingStates.choosing_date)
    await callback.message.edit_text(
        messages.get("booking.choose_date"),
        reply_markup=dates_keyboard(get_available_dates(settings), messages),
    )
    await callback.answer()


@router.callback_query(BookingActionCallback.filter(F.action == "back_time"))
async def back_to_time(callback: CallbackQuery, state: FSMContext) -> None:
    settings = load_settings()
    messages = load_messages()
    data = await state.get_data()
    target_date = date_type.fromisoformat(data["booking_date"])

    async with get_session() as session:
        available_times = await get_available_times(
            session, settings, data["master_id"], data["service_id"], target_date
        )

    await state.set_state(BookingStates.choosing_time)
    await callback.message.edit_text(
        messages.get(
            "booking.choose_time",
            master_name=settings.get_master(data["master_id"]).name,
            date=format_date_for_message(target_date),
        ),
        reply_markup=times_keyboard(available_times, messages),
    )
    await callback.answer()




@router.callback_query(BookingStates.choosing_time, TimeCallback.filter())
async def choose_time(callback: CallbackQuery, callback_data: TimeCallback, state: FSMContext) -> None:
    messages = load_messages()
    await state.update_data(booking_time=callback_data.time, comment=None)
    data = await state.get_data()

    async with get_session() as session:
        client = await get_client_by_id(session, data["client_id"])

    if client and client.phone:
        # Номер уже известен с прошлых записей — не спрашиваем повторно.
        await state.update_data(phone=client.phone)
        await state.set_state(BookingStates.confirming)
        await _render_confirm_screen(callback, state)
    else:
        await state.set_state(BookingStates.entering_phone)
        await callback.message.edit_text(messages.get("booking.phone_prompt"))
        await callback.message.answer(messages.get("booking.phone_prompt"), reply_markup=phone_request_keyboard(messages))

    await callback.answer()

@router.callback_query(BookingStates.confirming, BookingActionCallback.filter(F.action == "change_phone"))
async def request_phone_change(callback: CallbackQuery, state: FSMContext) -> None:
    messages = load_messages()
    await state.set_state(BookingStates.entering_phone)
    await callback.message.answer(messages.get("booking.phone_prompt"), reply_markup=phone_request_keyboard(messages))
    await callback.answer()

@router.message(BookingStates.entering_phone, F.contact)
async def save_phone_from_contact(message: Message, state: FSMContext) -> None:
    """Клиент поделился контактом через кнопку Telegram."""
    phone = message.contact.phone_number
    phone = phone if phone.startswith("+") else f"+{phone}"
    await _save_phone_and_show_confirm(message, state, phone)

@router.message(BookingStates.entering_phone, F.text == load_messages().get("booking.enter_phone_manually_button"))
async def ask_phone_manually(message: Message, state: FSMContext) -> None:
    messages = load_messages()
    await message.answer(messages.get("booking.phone_manual_prompt"), reply_markup=ReplyKeyboardRemove())

@router.message(BookingStates.entering_phone)
async def save_phone_from_text(message: Message, state: FSMContext) -> None:
    """Клиент ввёл номер вручную текстом."""
    messages = load_messages()
    normalized = normalize_phone(message.text or "")

    if normalized is None:
        await message.answer(messages.get("booking.phone_invalid"))
        return

    await _save_phone_and_show_confirm(message, state, normalized)

async def _save_phone_and_show_confirm(message: Message, state: FSMContext, phone: str) -> None:
    """Сохраняет телефон в БД и показывает (новым сообщением) экран подтверждения."""
    settings = load_settings()
    messages = load_messages()
    data = await state.get_data()

    async with get_session() as session:
        await update_phone(session, data["client_id"], phone)

    await state.update_data(phone=phone)
    await state.set_state(BookingStates.confirming)

    master = settings.get_master(data["master_id"])
    service = settings.get_service(data["service_id"])
    target_date = date_type.fromisoformat(data["booking_date"])

    summary = messages.get(
        "booking.confirm_summary",
        master_name=master.name,
        service_name=service.name,
        price=settings.format_price(service.price),
        date=format_date_for_message(target_date),
        time=data["booking_time"],
        phone=phone,
        comment=data.get("comment") or messages.get("booking.no_comment_placeholder"),
    )
    await message.answer(summary, reply_markup=ReplyKeyboardRemove())
    await message.answer(summary, reply_markup=confirm_keyboard(messages, has_comment=bool(data.get("comment"))))