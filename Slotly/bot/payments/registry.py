"""Фабрика провайдеров: собирает ТОЛЬКО включённых в settings.yml,
подставляя секреты из переменных окружения (.env).
"""
import os

from ..config import Settings
from .base import PaymentProvider
from .bepaid import BePaidProvider
from .yookassa import YooKassaProvider


def build_enabled_providers(settings: Settings) -> dict[str, PaymentProvider]:
    """Возвращает {имя_провайдера: экземпляр} для включённых в конфиге провайдеров."""
    base_url = os.environ["WEBHOOK_BASE_URL"].rstrip("/")
    providers: dict[str, PaymentProvider] = {}

    if settings.payment.providers.bepaid.enabled:
        providers["bepaid"] = BePaidProvider(
            shop_id=os.environ["BEPAID_SHOP_ID"],
            secret_key=os.environ["BEPAID_SECRET_KEY"],
            success_url=os.environ["PAYMENT_SUCCESS_URL"],
            fail_url=os.environ["PAYMENT_FAIL_URL"],
            notification_url=f"{base_url}/webhook/bepaid",
        )

    if settings.payment.providers.yookassa.enabled:
        providers["yookassa"] = YooKassaProvider(
            shop_id=os.environ["YOOKASSA_SHOP_ID"],
            secret_key=os.environ["YOOKASSA_SECRET_KEY"],
            return_url=os.environ["PAYMENT_SUCCESS_URL"],
        )

    return providers