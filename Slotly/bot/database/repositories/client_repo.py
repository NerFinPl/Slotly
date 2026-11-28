"""Репозиторий для работы с клиентами."""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Client


async def get_or_create_client(
    session: AsyncSession,
    telegram_id: int,
    username: str | None,
    full_name: str | None,
) -> Client:
    """Возвращает клиента по telegram_id, создавая его при первом обращении."""
    result = await session.execute(select(Client).where(Client.telegram_id == telegram_id))
    client = result.scalar_one_or_none()

    if client is not None:
        # Обновляем username/имя на случай, если пользователь их сменил.
        client.username = username
        client.full_name = full_name
        await session.commit()
        return client

    client = Client(telegram_id=telegram_id, username=username, full_name=full_name)
    session.add(client)
    await session.commit()
    await session.refresh(client)
    return client

async def get_client_by_id(session: AsyncSession, client_id: int) -> Client | None:
    """Возвращает клиента по внутреннему id (для проверки, есть ли уже сохранённый телефон)."""
    return await session.get(Client, client_id)


async def update_phone(session: AsyncSession, client_id: int, phone: str) -> Client:
    """Сохраняет/обновляет номер телефона клиента."""
    client = await session.get(Client, client_id)
    client.phone = phone
    await session.commit()
    await session.refresh(client)
    return client