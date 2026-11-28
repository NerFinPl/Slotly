"""Pydantic-схемы для валидации настроек бота (settings.yml)."""
from datetime import time
from typing import List, Optional

from pydantic import BaseModel, Field, HttpUrl, model_validator


class WorkingHours(BaseModel):
    """Часы работы барбершопа."""

    start: time
    end: time


class BarbershopInfo(BaseModel):
    """Общая информация о заведении."""

    name: str
    timezone: str
    working_hours: WorkingHours
    slot_duration_minutes: int = Field(gt=0)


class Service(BaseModel):
    """Услуга барбершопа (например, 'Мужская стрижка')."""

    id: int
    name: str
    price: int = Field(ge=0)
    # Реальная длительность услуги в минутах. Может быть больше,
    # чем slot_duration_minutes — тогда при записи нужно будет
    # занимать несколько слотов подряд (учтём это в slot_service.py).
    duration_minutes: int = Field(gt=0)


class Master(BaseModel):
    """Мастер барбершопа."""

    id: int
    name: str
    specialization: str
    photo: Optional[str] = None
    services: List[int] = Field(default_factory=list)  # id услуг, которые оказывает мастер


class PaymentConfig(BaseModel):
    """Настройки оплаты."""

    pay_now_label: str
    pay_on_arrival_label: str
    currency: str
    providers: PaymentProvidersConfig

    def enabled_provider_names(self) -> list[str]:
        """Возвращает имена провайдеров, включённых в конфиге (в заданном порядке)."""
        names: list[str] = []
        if self.providers.bepaid.enabled:
            names.append("bepaid")
        if self.providers.yookassa.enabled:
            names.append("yookassa")
        return names

    def get_provider_display_name(self, provider_name: str) -> str:
        """Возвращает человекочитаемое название провайдера для кнопки."""
        return getattr(self.providers, provider_name).display_name


class LateOption(BaseModel):
    """Один из вариантов кнопки 'Я опоздаю'."""

    minutes: int = Field(gt=0)
    label: str


class SupportConfig(BaseModel):
    """Контакт поддержки/менеджера."""

    manager_username: str
    manager_link: HttpUrl


class BookingRules(BaseModel):
    """Правила бронирования."""

    days_ahead: int = Field(gt=0)
    min_minutes_before_booking: int = Field(ge=0)


class Settings(BaseModel):
    """Корневая модель settings.yml."""

    barbershop: BarbershopInfo
    price_format: str = "{price} ₽"
    services: List[Service]
    masters: List[Master]
    payment: PaymentConfig
    late_options: List[LateOption]
    support: SupportConfig
    booking: BookingRules

    @model_validator(mode="after")
    def check_master_services_exist(self) -> "Settings":
        """Проверяет, что у каждого мастера указаны только существующие id услуг.

        Если в settings.yml опечатались в id услуги для мастера — бот
        не запустится и сразу укажет, в чём именно ошибка, вместо того
        чтобы падать позже во время диалога с клиентом.
        """
        valid_service_ids = {service.id for service in self.services}

        for master in self.masters:
            unknown_ids = set(master.services) - valid_service_ids
            if unknown_ids:
                raise ValueError(
                    f"Мастер '{master.name}' (id={master.id}) ссылается на "
                    f"несуществующие услуги: {sorted(unknown_ids)}"
                )

        return self

    def get_service(self, service_id: int) -> Service:
        """Возвращает услугу по id. Удобно вызывать из хендлеров."""
        for service in self.services:
            if service.id == service_id:
                return service
        raise ValueError(f"Услуга с id={service_id} не найдена в конфиге")

    def get_master(self, master_id: int) -> Master:
        """Возвращает мастера по id."""
        for master in self.masters:
            if master.id == master_id:
                return master
        raise ValueError(f"Мастер с id={master_id} не найден в конфиге")

    def get_master_services(self, master_id: int) -> List[Service]:
        """Возвращает список услуг, которые оказывает конкретный мастер."""
        master = self.get_master(master_id)
        return [self.get_service(service_id) for service_id in master.services]

    def format_price(self, price: int) -> str:
        """Форматирует цену согласно price_format из конфига."""
        return self.price_format.format(price=price)

class PaymentProviderSettings(BaseModel):
    """Настройка одного платёжного провайдера: включён ли и как называется."""

    enabled: bool = False
    display_name: str

class PaymentProvidersConfig(BaseModel):
    """Оба поддерживаемых провайдера. Секреты сюда не попадают — они в .env."""

    bepaid: PaymentProviderSettings
    yookassa: PaymentProviderSettings