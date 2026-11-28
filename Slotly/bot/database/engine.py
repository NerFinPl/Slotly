"""Подключение к БД: асинхронный движок и фабрика сессий."""
import os
from contextlib import asynccontextmanager
from typing import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from .models import Base

# На старте используем SQLite (dev), в проде переключение на PostgreSQL —
# это просто смена строки подключения в .env, код не меняется.
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./barbershop.db")

engine = create_async_engine(DATABASE_URL, echo=False)

# expire_on_commit=False — чтобы после commit() можно было спокойно читать
# атрибуты объекта (например, booking.id) без лишнего похода в БД.
async_session_factory = async_sessionmaker(engine, expire_on_commit=False)


async def init_db() -> None:
    """Создаёт таблицы в БД, если их ещё нет.

    Подходит для разработки. В проде структуру БД нужно менять через
    Alembic-миграции, а не через create_all, чтобы не терять данные.
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


@asynccontextmanager
async def get_session() -> AsyncIterator[AsyncSession]:
    """Контекстный менеджер сессии БД для использования в хендлерах:

        async with get_session() as session:
            await booking_repo.create_booking(session, ...)
    """
    async with async_session_factory() as session:
        yield session