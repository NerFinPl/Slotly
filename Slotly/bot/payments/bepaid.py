"""Интеграция с BePaid (checkout.bepaid.by) — провайдер для Республики Беларусь."""
import aiohttp

from .base import CreatedPayment, PaymentProvider, PaymentStatusResult

_API_BASE = "https://checkout.bepaid.by"


class BePaidProvider(PaymentProvider):
    name = "bepaid"

    def __init__(self, shop_id: str, secret_key: str, success_url: str, fail_url: str, notification_url: str) -> None:
        self._auth = aiohttp.BasicAuth(shop_id, secret_key)
        self._success_url = success_url
        self._fail_url = fail_url
        self._notification_url = notification_url

    async def create_payment(
        self, *, amount_minor_units: int, currency: str, description: str, order_id: str
    ) -> CreatedPayment:
        payload = {
            "checkout": {
                "transaction_type": "payment",
                "order": {
                    "amount": amount_minor_units,
                    "currency": currency,
                    "description": description,
                    "tracking_id": order_id,
                },
                "settings": {
                    "success_url": self._success_url,
                    "decline_url": self._fail_url,
                    "notification_url": self._notification_url,
                    "language": "ru",
                },
            }
        }

        async with aiohttp.ClientSession(auth=self._auth) as session:
            async with session.post(f"{_API_BASE}/ctp/api/checkouts", json=payload) as response:
                response.raise_for_status()
                data = await response.json()

        checkout = data["checkout"]
        return CreatedPayment(external_id=checkout["token"], confirmation_url=checkout["redirect_url"])

    async def fetch_payment_status(self, external_id: str) -> PaymentStatusResult:
        async with aiohttp.ClientSession(auth=self._auth) as session:
            async with session.get(f"{_API_BASE}/ctp/api/checkouts/{external_id}") as response:
                response.raise_for_status()
                data = await response.json()

        status = data["checkout"]["status"]
        return PaymentStatusResult(is_paid=status == "successful", raw_status=status)