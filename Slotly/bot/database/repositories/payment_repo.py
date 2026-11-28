"""Репозиторий для работы с платежами (таблица payments)."""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..models import Booking, Payment, PaymentStatus


async def create_payment_record(
    session: AsyncSession,
    booking_id: int,
    provider: str,
    external_id: str,
    amount_minor_units: int,
    currency: str,
    confirmation_url: str,
) -> Payment:
    """Фиксирует созданный (пока не оплаченный) платёж."""
    payment = Payment(
        booking_id=booking_id,
        provider=provider,
        external_id=external_id,
        amount=amount_minor_units,
        currency=currency,
        status=PaymentStatus.NOT_PAID,
        confirmation_url=confirmation_url,
    )
    session.add(payment)
    await session.commit()
    await session.refresh(payment)
    return payment


async def get_payment_by_external_id(session: AsyncSession, provider: str, external_id: str) -> Payment | None:
    """Ищет платёж по id провайдера для обработки вебхука.

    booking и booking.client подгружаются заранее (selectinload), так как
    в асинхронном SQLAlchemy нельзя "лениво" обращаться к связям после
    выхода из сессии — это привело бы к ошибке в обработчике вебхука.
    """
    result = await session.execute(
        select(Payment)
        .options(selectinload(Payment.booking).selectinload(Booking.client))
        .where(Payment.provider == provider, Payment.external_id == external_id)
    )
    return result.scalar_one_or_none()


async def mark_payment_paid(session: AsyncSession, payment: Payment) -> Payment:
    """Отмечает платёж и связанную запись как оплаченные."""
    payment.status = PaymentStatus.PAID
    payment.booking.payment_status = PaymentStatus.PAID
    await session.commit()
    await session.refresh(payment)
    return payment