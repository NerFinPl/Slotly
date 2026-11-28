"""Репозиторий для работы с записями клиентов к мастерам.

Содержит ключевую бизнес-логику защиты от двойного бронирования:
1. is_slot_free() — проверка пересечения диапазонов времени ДО вставки.
2. create_booking() — повторная проверка внутри транзакции + перехват
   нарушения уникального индекса БД как финальная подстраховка от гонки
   (два пользователя жмут "Подтвердить" одновременно).
"""
from datetime import date as date_type, time as time_type

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..exceptions import BookingNotFoundError, SlotAlreadyBookedError
from ..models import Booking, BookingStatus, PaymentMethod
from ...utils.datetime_utils import ranges_overlap, time_to_minutes


async def get_active_bookings_for_master_and_date(
    session: AsyncSession, master_id: int, booking_date: date_type
) -> list[Booking]:
    """Возвращает все активные записи мастера на указанную дату ОДНИМ запросом.

    Используется и для точечной проверки одного слота (is_slot_free),
    и для массовой генерации списка свободного времени (slot_service),
    чтобы не делать по отдельному запросу на каждый кандидат времени.
    """
    result = await session.execute(
        select(Booking).where(
            Booking.master_id == master_id,
            Booking.booking_date == booking_date,
            Booking.status == BookingStatus.CONFIRMED,
        )
    )
    return list(result.scalars().all())


async def is_slot_free(
    session: AsyncSession,
    master_id: int,
    booking_date: date_type,
    start_time: time_type,
    duration_minutes: int,
    exclude_booking_id: int | None = None,
) -> bool:
    """Проверяет, свободен ли у мастера диапазон [start_time, start_time+duration).

    exclude_booking_id используется при переносе записи: текущая запись
    не должна сама себе мешать при проверке на новое время.
    """
    existing_bookings = await get_active_bookings_for_master_and_date(session, master_id, booking_date)

    new_start = time_to_minutes(start_time)
    new_end = new_start + duration_minutes

    for existing in existing_bookings:
        if exclude_booking_id is not None and existing.id == exclude_booking_id:
            continue

        existing_start = time_to_minutes(existing.booking_time)
        existing_end = existing_start + existing.duration_minutes

        if ranges_overlap(new_start, new_end, existing_start, existing_end):
            return False

    return True


async def create_booking(
    session: AsyncSession,
    client_id: int,
    master_id: int,
    service_id: int,
    booking_date: date_type,
    booking_time: time_type,
    duration_minutes: int,
    price: int,
    comment: str | None = None,
    payment_method: PaymentMethod | None = None,
) -> Booking:
    slot_is_free = await is_slot_free(session, master_id, booking_date, booking_time, duration_minutes)
    if not slot_is_free:
        raise SlotAlreadyBookedError()

    booking = Booking(
        client_id=client_id,
        master_id=master_id,
        service_id=service_id,
        booking_date=booking_date,
        booking_time=booking_time,
        duration_minutes=duration_minutes,
        price=price,
        comment=comment,
        payment_method=payment_method,
        status=BookingStatus.CONFIRMED,
    )
    session.add(booking)

    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise SlotAlreadyBookedError()

    await session.refresh(booking)
    return booking


async def get_booking(session: AsyncSession, booking_id: int, client_id: int) -> Booking:
    """Возвращает запись клиента по id, проверяя, что она принадлежит ему."""
    result = await session.execute(
        select(Booking).where(Booking.id == booking_id, Booking.client_id == client_id)
    )
    booking = result.scalar_one_or_none()
    if booking is None:
        raise BookingNotFoundError()
    return booking


async def get_client_active_bookings(session: AsyncSession, client_id: int) -> list[Booking]:
    """Возвращает все активные (confirmed) записи клиента, отсортированные по дате."""
    result = await session.execute(
        select(Booking)
        .where(Booking.client_id == client_id, Booking.status == BookingStatus.CONFIRMED)
        .order_by(Booking.booking_date, Booking.booking_time)
    )
    return list(result.scalars().all())


async def cancel_booking(session: AsyncSession, booking_id: int, client_id: int) -> Booking:
    """Отменяет запись клиента (статус -> cancelled, слот освобождается)."""
    booking = await get_booking(session, booking_id, client_id)
    booking.status = BookingStatus.CANCELLED
    await session.commit()
    await session.refresh(booking)
    return booking


async def reschedule_booking(
    session: AsyncSession,
    booking_id: int,
    client_id: int,
    new_date: date_type,
    new_time: time_type,
) -> Booking:
    """Переносит запись клиента на новую дату/время с той же защитой от двойного бронирования."""
    booking = await get_booking(session, booking_id, client_id)

    slot_is_free = await is_slot_free(
        session,
        booking.master_id,
        new_date,
        new_time,
        booking.duration_minutes,
        exclude_booking_id=booking.id,
    )
    if not slot_is_free:
        raise SlotAlreadyBookedError()

    booking.booking_date = new_date
    booking.booking_time = new_time

    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise SlotAlreadyBookedError()

    await session.refresh(booking)
    return booking


async def set_late_minutes(session: AsyncSession, booking_id: int, client_id: int, minutes: int) -> Booking:
    """Отмечает в записи, на сколько минут опаздывает клиент."""
    booking = await get_booking(session, booking_id, client_id)
    booking.late_minutes = minutes
    await session.commit()
    await session.refresh(booking)
    return booking