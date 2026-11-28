"""HTTP-сервер приёма вебхуков от BePaid и ЮKassa.

Важно: мы НИКОГДА не доверяем статусу из тела входящего запроса напрямую —
он не защищён надёжной подписью в обоих провайдерах по умолчанию. Вместо
этого при любом вебхуке перезапрашиваем реальный статус платежа у самого
провайдера через fetch_payment_status() с нашими секретными ключами.
"""
import logging

from aiogram import Bot
from aiohttp import web

from ..config import load_messages, load_settings
from ..database.engine import get_session
from ..database.models import PaymentStatus
from ..database.repositories.payment_repo import get_payment_by_external_id, mark_payment_paid
from ..payments.registry import build_enabled_providers

logger = logging.getLogger(__name__)


def create_webhook_app(bot: Bot) -> web.Application:
    """Собирает aiohttp-приложение с маршрутами вебхуков обоих провайдеров."""
    app = web.Application()
    app["bot"] = bot
    app.router.add_post("/webhook/bepaid", _handle_bepaid_webhook)
    app.router.add_post("/webhook/yookassa", _handle_yookassa_webhook)
    return app


async def _handle_bepaid_webhook(request: web.Request) -> web.Response:
    payload = await request.json()
    external_id = payload.get("checkout", {}).get("token")
    await _confirm_and_notify(request.app["bot"], provider_name="bepaid", external_id=external_id)
    return web.Response(status=200)


async def _handle_yookassa_webhook(request: web.Request) -> web.Response:
    payload = await request.json()
    external_id = payload.get("object", {}).get("id")
    await _confirm_and_notify(request.app["bot"], provider_name="yookassa", external_id=external_id)
    return web.Response(status=200)


async def _confirm_and_notify(bot: Bot, provider_name: str, external_id: str | None) -> None:
    """Перепроверяет статус платежа у провайдера и, если он реально оплачен,
    обновляет БД и присылает клиенту подтверждение в Telegram."""
    if not external_id:
        logger.warning("Вебхук %s пришёл без external_id", provider_name)
        return

    settings = load_settings()
    providers = build_enabled_providers(settings)
    provider = providers.get(provider_name)
    if provider is None:
        logger.warning("Провайдер %s прислал вебхук, но отключён в конфиге", provider_name)
        return

    status = await provider.fetch_payment_status(external_id)
    if not status.is_paid:
        logger.info("Платёж %s/%s ещё не оплачен (%s)", provider_name, external_id, status.raw_status)
        return

    messages = load_messages()

    async with get_session() as session:
        payment = await get_payment_by_external_id(session, provider_name, external_id)
        if payment is None:
            logger.warning("Платёж %s/%s не найден в БД", provider_name, external_id)
            return
        if payment.status == PaymentStatus.PAID:
            return  # вебхук пришёл повторно — уже обработан

        payment = await mark_payment_paid(session, payment)
        client_telegram_id = payment.booking.client.telegram_id

    await bot.send_message(client_telegram_id, messages.get("payment.online_payment_confirmed"))