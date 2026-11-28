"""Общий интерфейс платёжного провайдера.

Хендлеры работают только с этим протоколом и не знают деталей
конкретного провайдера (BePaid, ЮKassa) — это позволяет подключать
или отключать провайдеров в конфиге без единой правки в handlers/.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class CreatedPayment:
    """Результат создания платежа: id у провайдера и ссылка на оплату."""

    external_id: str
    confirmation_url: str


@dataclass
class PaymentStatusResult:
    """Статус платежа, подтверждённый напрямую самим провайдером."""

    is_paid: bool
    raw_status: str


class PaymentProvider(ABC):
    """Базовый класс платёжного провайдера."""

    name: str

    @abstractmethod
    async def create_payment(
        self, *, amount_minor_units: int, currency: str, description: str, order_id: str
    ) -> CreatedPayment:
        """Создаёт платёж и возвращает ссылку для оплаты клиентом."""

    @abstractmethod
    async def fetch_payment_status(self, external_id: str) -> PaymentStatusResult:
        """Запрашивает у провайдера РЕАЛЬНЫЙ статус платежа по его id.

        Используется при получении вебхука: мы никогда не доверяем статусу
        из тела запроса напрямую (его легко подделать), а перепроверяем
        его отдельным запросом к API провайдера с нашими секретными ключами.
        """