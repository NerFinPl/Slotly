"""Модели SQLAlchemy: клиенты и их записи к мастерам.

Важно: мастера и услуги хранятся в settings.yml (config/models.py),
а не в БД — поэтому Booking.master_id и Booking.service_id — это
обычные Integer, ссылающиеся на id из конфига, а не ForeignKey.
"""
import enum
from datetime import date as date_type, datetime, time as time_type

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, Index, Integer, String, Text, Time, UniqueConstraint, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Базовый класс для всех моделей проекта."""


class BookingStatus(str, enum.Enum):
    """Статус записи клиента."""

    CONFIRMED = "confirmed"    # запись активна и подтверждена
    CANCELLED = "cancelled"     # клиент отменил запись
    COMPLETED = "completed"      # визит состоялся (для истории)


class PaymentMethod(str, enum.Enum):
    """Способ оплаты, выбранный клиентом."""

    PAY_NOW = "pay_now"                # оплата сейчас онлайн
    PAY_ON_ARRIVAL = "pay_on_arrival"    # оплата в салоне после визита


class PaymentStatus(str, enum.Enum):
    """Статус оплаты записи."""

    NOT_PAID = "not_paid"   # ещё не оплачено (в т.ч. если выбрано "оплата в салоне")
    PAID = "paid"            # оплата онлайн прошла успешно


class Client(Base):
    """Клиент барбершопа — привязан к Telegram-аккаунту."""

    __tablename__ = "clients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Telegram user id уникален и используется для поиска клиента при каждом сообщении.
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True, nullable=False)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    full_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    bookings: Mapped[list["Booking"]] = relationship(back_populates="client", cascade="all, delete-orphan")


class Booking(Base):
    """Запись клиента к мастеру на конкретную дату и время."""

    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)

    # id из settings.yml — не ForeignKey, так как мастера/услуги не хранятся в БД.
    master_id: Mapped[int] = mapped_column(Integer, nullable=False)
    service_id: Mapped[int] = mapped_column(Integer, nullable=False)

    booking_date: Mapped[date_type] = mapped_column(Date, nullable=False)
    booking_time: Mapped[time_type] = mapped_column(Time, nullable=False)
    # Снимок длительности услуги на момент записи (в минутах). Хранится отдельно
    # от конфига, чтобы изменение длительности услуги в будущем не ломало
    # уже существующие записи и правильно считало занятые слоты "задним числом".
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)

    status: Mapped[BookingStatus] = mapped_column(
        String(16), default=BookingStatus.CONFIRMED, nullable=False
    )

    payment_method: Mapped[PaymentMethod | None] = mapped_column(String(16), nullable=True)
    payment_status: Mapped[PaymentStatus] = mapped_column(
        String(16), default=PaymentStatus.NOT_PAID, nullable=False
    )

    comment: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Заполняется, когда клиент нажал "Я опоздаю".
    late_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    client: Mapped["Client"] = relationship(back_populates="bookings")

    __table_args__ = (
        # Главная защита от двойного бронирования на уровне БД.
        # Уникальность действует ТОЛЬКО для активных (confirmed) записей —
        # отменённая запись не должна блокировать слот для других клиентов.
        # sqlite_where/postgresql_where делают индекс частичным (partial unique index)
        # сразу для обеих СУБД, на случай будущего перехода с SQLite на PostgreSQL.
        Index(
            "uq_active_master_slot",
            "master_id",
            "booking_date",
            "booking_time",
            unique=True,
            sqlite_where=text("status = 'confirmed'"),
            postgresql_where=text("status = 'confirmed'"),
        ),
        
    )
    price: Mapped[int] = mapped_column(Integer, nullable=False)

    payments: Mapped[list["Payment"]] = relationship(back_populates="booking", cascade="all, delete-orphan")

class PaymentProvider(str, enum.Enum):
    """Провайдер, через который прошёл конкретный платёж."""

    BEPAID = "bepaid"
    YOOKASSA = "yookassa"


class Payment(Base):
    """Одна попытка онлайн-оплаты записи через внешнего провайдера."""

    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False)

    provider: Mapped[PaymentProvider] = mapped_column(String(16), nullable=False)
    # id транзакции в системе провайдера — по нему ищем платёж при обработке вебхука.
    external_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)

    # Сумма в минимальных единицах валюты (копейки) — чтобы не работать с float.
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)

    status: Mapped[PaymentStatus] = mapped_column(String(16), default=PaymentStatus.NOT_PAID, nullable=False)
    confirmation_url: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    booking: Mapped["Booking"] = relationship(back_populates="payments")

    __table_args__ = (
        UniqueConstraint("provider", "external_id", name="uq_payment_provider_external_id"),
    )