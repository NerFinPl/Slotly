"""Интеграция с ЮKassa (api.yookassa.ru) — провайдер для Российской Федерации.

Документация: https://yookassa.ru/developers/api
"""
import logging
import ssl
import uuid

import aiohttp
import certifi

from .base import CreatedPayment, PaymentProvider, PaymentStatusResult

logger = logging.getLogger(__name__)

_API_BASE = "https://api.yookassa.ru/v3"

# Единый SSL-контекст на базе актуального набора корневых сертификатов certifi.
# Нужен из-за окружений (антивирус с SSL-инспекцией, устаревший системный
# стор сертификатов на Windows и т.п.), где стандартная проверка aiohttp
# падает с "unable to get local issuer certificate" именно для некоторых хостов.
_SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())


class YooKassaProvider(PaymentProvider):
    """Провайдер оплаты через ЮKassa (для юрлиц/ИП, зарегистрированных в РФ)."""

    name = "yookassa"

    def __init__(self, shop_id: str, secret_key: str, return_url: str) -> None:
        self._auth = aiohttp.BasicAuth(shop_id, secret_key)
        self._return_url = return_url

    async def create_payment(
        self, *, amount_minor_units: int, currency: str, description: str, order_id: str
    ) -> CreatedPayment:
        """Создаёт платёж в ЮKassa и возвращает ссылку для оплаты клиентом."""
        # ЮKassa требует сумму СТРОКОЙ в основных единицах валюты (рублях),
        # с ровно двумя знаками после точки — "150.00", а не "150" и не 150.
        amount_major_units = f"{amount_minor_units / 100:.2f}"

        payload = {
            "amount": {"value": amount_major_units, "currency": currency},
            "capture": True,
            "confirmation": {"type": "redirect", "return_url": self._return_url},
            "description": description,
            "metadata": {"order_id": order_id},
        }
        # Idempotence-Key защищает от повторного списания при повторной
        # отправке того же запроса (например, при ретрае на нестабильной сети).
        headers = {"Idempotence-Key": str(uuid.uuid4())}

        data = await self._request("POST", "/payments", json=payload, headers=headers)

        return CreatedPayment(
            external_id=data["id"],
            confirmation_url=data["confirmation"]["confirmation_url"],
        )

    async def fetch_payment_status(self, external_id: str) -> PaymentStatusResult:
        """Запрашивает у ЮKassa реальный статус платежа по его id.

        Используется при обработке вебхука — мы никогда не доверяем статусу
        из тела самого вебхука напрямую, а перепроверяем его здесь отдельным
        запросом с нашими секретными ключами.
        """
        data = await self._request("GET", f"/payments/{external_id}")
        status = data["status"]
        return PaymentStatusResult(is_paid=status == "succeeded", raw_status=status)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict | None = None,
        headers: dict | None = None,
    ) -> dict:
        """Общий метод для HTTP-запросов к ЮKassa с логированием тела ответа при ошибке.

        Без этого aiohttp.raise_for_status() даёт пустой message='' и приходится
        гадать, что именно не понравилось ЮKassa в запросе — тело ответа содержит
        поле description с точной причиной (невалидный параметр, отсутствующий
        чек и т.п.), поэтому логируем его ДО вызова raise_for_status().
        """
        connector = aiohttp.TCPConnector(ssl=_SSL_CONTEXT)
        url = f"{_API_BASE}{path}"

        async with aiohttp.ClientSession(auth=self._auth, connector=connector) as session:
            async with session.request(method, url, json=json, headers=headers) as response:
                if response.status >= 400:
                    body_text = await response.text()
                    logger.error(
                        "YooKassa %s %s %s: %s",
                        method,
                        url,
                        response.status,
                        body_text,
                    )
                response.raise_for_status()
                return await response.json()