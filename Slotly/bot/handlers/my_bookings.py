"""Хендлеры раздела 'Мои записи': просмотр, отмена, перенос, отметка опоздания."""
from datetime import date as date_type, datetime

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from ..config import load_messages, load_settings
from ..database.engine import get_session
from ..database.exceptions import BookingNotFoundError, SlotAlreadyBookedError
from ..database.repositories.booking_repo import (
    cancel_booking,
    get_booking,
    get_client_active_bookings,
    reschedule_booking,
    set_late_minutes,
)
from ..database.repositories.client_repo import get_or_create_client
from ..keyboards.booking_kb import dates_keyboard, times_keyboard
from ..keyboards.callback_data import (
    BookingActionCallback,
    CancelConfirmCallback,
    DateCallback,
    LateMinutesCallback,
    MyBookingActionCallback,
    MyBookingCallback,
    TimeCallback,
)
from ..keyboards.my_bookings_kb import (
    booking_detail_keyboard,
    bookings_list_keyboard,
    cancel_confirm_keyboard,
    late_options_keyboard,
    reschedule_confirm_keyboard,
)
from ..services.slot_service import get_available_dates, get_available_times
from ..states.reschedule_states import RescheduleStates
from ..utils.datetime_utils import format_date_for_message

router = Router(name="my_bookings")


async def _get_current_client_id(event, session) -> int:
    """Достаёт (или создаёт) клиента по telegram_id пользователя, вызвавшего событие."""
    user = event.from_user
    client = await get_or_create_client(session, telegram_id=user.id, username=user.username, full_name=user.full_name)
    return client.id


def _format_booking_detail(settings, messages, booking) -> str:
    """Общий текст с деталями записи — переиспользуется в нескольких местах."""
    master = settings.get_master(booking.master_id)
    service = settings.get_service(booking.service_id)
    return messages.get(
        "my_bookings.list_item",
        master_name=master.name,
        service_name=service.name,
        price=settings.format_price(service.price),
        date=format_date_for_message(booking.booking_date),
        time=booking.booking_time.strftime("%H:%M"),
    )


@router.message(F.text == load_messages().get("menu.my_bookings"))
async def show_my_bookings(message: Message, state: FSMContext) -> None:
    """Показывает список активных записей клиента."""
    await state.clear()
    settings = load_settings()
    messages = load_messages()

    async with get_session() as session:
        client_id = await _get_current_client_id(message, session)
        bookings = await get_client_active_bookings(session, client_id)

    await state.update_data(client_id=client_id)

    if not bookings:
        await message.answer(messages.get("my_bookings.empty"))
        return

    await message.answer(
        messages.get("my_bookings.choose_booking"),
        reply_markup=bookings_list_keyboard(bookings, settings, messages),
    )


@router.callback_query(BookingActionCallback.filter(F.action == "my_bookings_refresh"))
async def refresh_my_bookings(callback: CallbackQuery, state: FSMContext) -> None:
    """Возврат к списку записей (кнопка 'Назад к списку' на экране деталей)."""
    settings = load_settings()
    messages = load_messages()
    data = await state.get_data()

    async with get_session() as session:
        bookings = await get_client_active_bookings(session, data["client_id"])

    if not bookings:
        await callback.message.edit_text(messages.get("my_bookings.empty"))
        await callback.answer()
        return

    await callback.message.edit_text(
        messages.get("my_bookings.choose_booking"),
        reply_markup=bookings_list_keyboard(bookings, settings, messages),
    )
    await callback.answer()


@router.callback_query(MyBookingCallback.filter())
async def show_booking_detail(callback: CallbackQuery, callback_data: MyBookingCallback, state: FSMContext) -> None:
    """Показывает детали конкретной записи и кнопки действий над ней."""
    settings = load_settings()
    messages = load_messages()
    data = await state.get_data()

    async with get_session() as session:
        try:
            booking = await get_booking(session, callback_data.booking_id, data["client_id"])
        except BookingNotFoundError:
            await callback.answer(messages.get("errors.generic"), show_alert=True)
            return

    await callback.message.edit_text(
        _format_booking_detail(settings, messages, booking),
        reply_markup=booking_detail_keyboard(messages, booking.id),
    )
    await callback.answer()


# ---------------------------------------------------------------------------
# Отмена записи
# ---------------------------------------------------------------------------

@router.callback_query(MyBookingActionCallback.filter(F.action == "cancel"))
async def ask_cancel_confirmation(callback: CallbackQuery, callback_data: MyBookingActionCallback, state: FSMContext) -> None:
    settings = load_settings()
    messages = load_messages()
    data = await state.get_data()

    async with get_session() as session:
        booking = await get_booking(session, callback_data.booking_id, data["client_id"])

    master = settings.get_master(booking.master_id)
    text = messages.get(
        "my_bookings.cancel_confirm",
        master_name=master.name,
        date=format_date_for_message(booking.booking_date),
        time=booking.booking_time.strftime("%H:%M"),
    )
    await callback.message.edit_text(text, reply_markup=cancel_confirm_keyboard(messages, booking.id))
    await callback.answer()


@router.callback_query(CancelConfirmCallback.filter(F.confirm == True))
async def do_cancel_booking(callback: CallbackQuery, callback_data: CancelConfirmCallback, state: FSMContext) -> None:
    messages = load_messages()
    data = await state.get_data()

    async with get_session() as session:
        await cancel_booking(session, callback_data.booking_id, data["client_id"])

    await callback.message.edit_text(messages.get("my_bookings.cancelled"))
    await callback.answer()


@router.callback_query(CancelConfirmCallback.filter(F.confirm == False))
async def decline_cancel_booking(callback: CallbackQuery, callback_data: CancelConfirmCallback, state: FSMContext) -> None:
    """Пользователь передумал отменять — возвращаем экран деталей записи."""
    settings = load_settings()
    messages = load_messages()
    data = await state.get_data()

    async with get_session() as session:
        booking = await get_booking(session, callback_data.booking_id, data["client_id"])

    await callback.message.edit_text(
        _format_booking_detail(settings, messages, booking),
        reply_markup=booking_detail_keyboard(messages, booking.id),
    )
    await callback.answer()


# ---------------------------------------------------------------------------
# Перенос записи
# ---------------------------------------------------------------------------

@router.callback_query(MyBookingActionCallback.filter(F.action == "reschedule"))
async def start_reschedule(callback: CallbackQuery, callback_data: MyBookingActionCallback, state: FSMContext) -> None:
    settings = load_settings()
    messages = load_messages()

    await state.update_data(reschedule_booking_id=callback_data.booking_id)
    await state.set_state(RescheduleStates.choosing_date)

    await callback.message.edit_text(
        messages.get("booking.choose_date"),
        reply_markup=dates_keyboard(get_available_dates(settings), messages),
    )
    await callback.answer()


@router.callback_query(RescheduleStates.choosing_date, DateCallback.filter())
async def reschedule_choose_date(callback: CallbackQuery, callback_data: DateCallback, state: FSMContext) -> None:
    settings = load_settings()
    messages = load_messages()
    data = await state.get_data()
    target_date = date_type.fromisoformat(callback_data.date)

    async with get_session() as session:
        booking = await get_booking(session, data["reschedule_booking_id"], data["client_id"])
        # exclude_booking_id — чтобы собственное старое время записи не мешало ей же самой.
        available_times = await get_available_times(
            session, settings, booking.master_id, booking.service_id, target_date,
            exclude_booking_id=booking.id,
        )

    master = settings.get_master(booking.master_id)

    if not available_times:
        await callback.message.edit_text(
            messages.get("booking.no_slots", master_name=master.name),
            reply_markup=dates_keyboard(get_available_dates(settings), messages),
        )
        await callback.answer()
        return

    await state.update_data(reschedule_date=callback_data.date)
    await state.set_state(RescheduleStates.choosing_time)

    await callback.message.edit_text(
        messages.get("booking.choose_time", master_name=master.name, date=format_date_for_message(target_date)),
        reply_markup=times_keyboard(available_times, messages),
    )
    await callback.answer()


@router.callback_query(RescheduleStates.choosing_time, TimeCallback.filter())
async def reschedule_choose_time(callback: CallbackQuery, callback_data: TimeCallback, state: FSMContext) -> None:
    settings = load_settings()
    messages = load_messages()

    await state.update_data(reschedule_time=callback_data.time)
    await state.set_state(RescheduleStates.confirming)
    data = await state.get_data()

    async with get_session() as session:
        booking = await get_booking(session, data["reschedule_booking_id"], data["client_id"])

    master = settings.get_master(booking.master_id)
    target_date = date_type.fromisoformat(data["reschedule_date"])

    text = (
        messages.get("my_bookings.reschedule_prompt", master_name=master.name)
        + f"\n\n📅 {format_date_for_message(target_date)}, 🕐 {callback_data.time}"
    )
    await callback.message.edit_text(text, reply_markup=reschedule_confirm_keyboard(messages))
    await callback.answer()


@router.callback_query(RescheduleStates.confirming, BookingActionCallback.filter(F.action == "reschedule_confirm"))
async def reschedule_confirm(callback: CallbackQuery, state: FSMContext) -> None:
    messages = load_messages()
    data = await state.get_data()

    target_date = date_type.fromisoformat(data["reschedule_date"])
    target_time = datetime.strptime(data["reschedule_time"], "%H:%M").time()

    async with get_session() as session:
        try:
            await reschedule_booking(
                session, data["reschedule_booking_id"], data["client_id"], target_date, target_time
            )
        except SlotAlreadyBookedError:
            # Пока клиент выбирал время, слот заняли — переносим его обратно к выбору даты.
            await callback.message.edit_text(messages.get("booking.slot_taken"))
            await state.set_state(None)
            await callback.answer()
            return

    await callback.message.edit_text(
        messages.get("my_bookings.rescheduled", date=format_date_for_message(target_date), time=data["reschedule_time"])
    )
    await state.set_state(None)
    await callback.answer()


@router.callback_query(RescheduleStates.confirming, BookingActionCallback.filter(F.action == "reschedule_cancel"))
async def reschedule_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    messages = load_messages()
    await state.set_state(None)
    await callback.message.edit_text(messages.get("menu.cancel"))
    await callback.answer()


# ---------------------------------------------------------------------------
# "Я опоздаю"
# ---------------------------------------------------------------------------

@router.callback_query(MyBookingActionCallback.filter(F.action == "late"))
async def show_late_options(callback: CallbackQuery, callback_data: MyBookingActionCallback, state: FSMContext) -> None:
    settings = load_settings()
    messages = load_messages()

    await callback.message.edit_text(
        messages.get("late.choose_delay"),
        reply_markup=late_options_keyboard(settings, callback_data.booking_id),
    )
    await callback.answer()


@router.callback_query(LateMinutesCallback.filter())
async def notify_late(callback: CallbackQuery, callback_data: LateMinutesCallback, state: FSMContext) -> None:
    settings = load_settings()
    messages = load_messages()
    data = await state.get_data()

    async with get_session() as session:
        booking = await set_late_minutes(session, callback_data.booking_id, data["client_id"], callback_data.minutes)

    master = settings.get_master(booking.master_id)
    # TODO: когда у мастеров появятся собственные telegram-чаты в конфиге,
    # здесь же нужно будет отправить уведомление об опоздании самому мастеру.
    await callback.message.edit_text(messages.get("late.notified", master_name=master.name, minutes=callback_data.minutes))
    await callback.answer()