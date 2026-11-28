"""Сервис генерации доступных для записи дат и временных слотов.

Учитывает:
- часы работы барбершопа и шаг сетки времени (settings.barbershop);
- реальную длительность выбранной услуги — она может занимать несколько
  шагов сетки подряд (например, услуга 60 мин при шаге сетки 30 мин);
- уже существующие активные записи мастера на выбранную дату;
- минимальный отступ перед записью (booking.min_minutes_before_booking) —
  нельзя записаться "прямо сейчас" впритык;
- горизонт бронирования вперёд (booking.days_ahead).
"""
from datetime import date as date_type, time as time_type, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from ..config import Settings
from ..database.repositories.booking_repo import get_active_bookings_for_master_and_date
from ..utils.datetime_utils import get_now, minutes_to_time, ranges_overlap, time_to_minutes


def get_available_dates(settings: Settings) -> list[date_type]:
    """Возвращает список дат, доступных для записи: от сегодня до +days_ahead включительно."""
    today = get_now(settings.barbershop.timezone).date()
    return [today + timedelta(days=offset) for offset in range(settings.booking.days_ahead + 1)]


async def get_available_times(
    session: AsyncSession,
    settings: Settings,
    master_id: int,
    service_id: int,
    target_date: date_type,
    exclude_booking_id: int | None = None,
) -> list[time_type]:
    """Возвращает список свободных времён начала записи на target_date.

    Каждый возвращаемый слот гарантированно вмещает всю длительность услуги
    в рамках рабочего дня и не пересекается ни с одной активной записью мастера.

    exclude_booking_id передаётся при переносе записи — чтобы собственная
    (переносимая) запись клиента не блокировала её же старое время в списке.
    """
    service = settings.get_service(service_id)
    duration = service.duration_minutes
    step = settings.barbershop.slot_duration_minutes

    day_start = time_to_minutes(settings.barbershop.working_hours.start)
    day_end = time_to_minutes(settings.barbershop.working_hours.end)

    now = get_now(settings.barbershop.timezone)
    if target_date < now.date():
        return []  # прошедшая дата — свободных слотов нет

    # Загружаем все активные записи мастера на эту дату ОДНИМ запросом,
    # а не отдельным запросом на каждый из ~20-30 кандидатов времени.
    existing_bookings = await get_active_bookings_for_master_and_date(session, master_id, target_date)
    busy_ranges = [
        (time_to_minutes(booking.booking_time), time_to_minutes(booking.booking_time) + booking.duration_minutes)
        for booking in existing_bookings
        if booking.id != exclude_booking_id
    ]

    # Если выбрана сегодняшняя дата — отсекаем слоты, которые наступят
    # раньше, чем через min_minutes_before_booking от текущего момента.
    earliest_allowed_minutes: int | None = None
    if target_date == now.date():
        earliest = now + timedelta(minutes=settings.booking.min_minutes_before_booking)
        earliest_allowed_minutes = earliest.hour * 60 + earliest.minute

    available_times: list[time_type] = []
    candidate_start = day_start

    while candidate_start + duration <= day_end:
        candidate_end = candidate_start + duration

        is_too_soon = earliest_allowed_minutes is not None and candidate_start < earliest_allowed_minutes
        has_conflict = any(
            ranges_overlap(candidate_start, candidate_end, busy_start, busy_end)
            for busy_start, busy_end in busy_ranges
        )

        if not is_too_soon and not has_conflict:
            available_times.append(minutes_to_time(candidate_start))

        candidate_start += step

    return available_times