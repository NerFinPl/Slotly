"""CallbackData-классы для инлайн-кнопок бота."""
from aiogram.filters.callback_data import CallbackData


# --- Callback-данные процесса создания новой записи ---

class MasterCallback(CallbackData, prefix="master"):
    master_id: int


class ServiceCallback(CallbackData, prefix="service"):
    service_id: int


class DateCallback(CallbackData, prefix="date"):
    date: str  # ISO-формат YYYY-MM-DD


class TimeCallback(CallbackData, prefix="time", sep="#"):
    """Нажатие на кнопку выбора времени. Время хранится в формате HH:MM."""

    time: str


class BookingActionCallback(CallbackData, prefix="baction"):
    """Общие действия в диалогах (назад / отмена / подтвердить и т.п.)."""

    action: str


class PaymentCallback(CallbackData, prefix="payment"):
    """method: 'pay_now' | 'pay_on_arrival'. provider: 'bepaid' / 'yookassa' / 'none'."""

    method: str
    provider: str

class MyBookingCallback(CallbackData, prefix="mybooking"):
    """Выбор конкретной записи из списка."""

    booking_id: int


class MyBookingActionCallback(CallbackData, prefix="mbaction"):
    """Действие над выбранной записью: reschedule / cancel / late."""

    action: str
    booking_id: int


class CancelConfirmCallback(CallbackData, prefix="cancelconfirm"):
    """Подтверждение или отказ от отмены записи."""

    booking_id: int
    confirm: bool


class LateMinutesCallback(CallbackData, prefix="late"):
    """Выбор варианта опоздания из настроенного в конфиге списка."""

    booking_id: int
    minutes: int