"""Вспомогательные функции для работы с датами и временем.

Вынесены отдельно, так как используются сразу в нескольких слоях:
repositories (сравнение интервалов), services (генерация слотов)
и handlers (форматирование текста для пользователя).
"""
from datetime import date as date_type, datetime, time as time_type
from zoneinfo import ZoneInfo

_WEEKDAYS_RU = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
_MONTHS_RU = [
    "янв", "фев", "мар", "апр", "мая", "июн",
    "июл", "авг", "сен", "окт", "ноя", "дек",
]

def format_date_for_message(value: date_type) -> str:
    """Форматирует дату для показа пользователю, например '24 ноября (пн)'."""
    weekdays = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]
    months = [
        "января", "февраля", "марта", "апреля", "мая", "июня",
        "июля", "августа", "сентября", "октября", "ноября", "декабря",
    ]
    return f"{value.day} {months[value.month - 1]} ({weekdays[value.weekday()]})"

def get_now(timezone_name: str) -> datetime:
    """Возвращает текущее время в часовом поясе барбершопа из конфига."""
    return datetime.now(ZoneInfo(timezone_name))


def time_to_minutes(value: time_type) -> int:
    """Переводит time в минуты от полуночи — удобно для сравнения диапазонов."""
    return value.hour * 60 + value.minute


def minutes_to_time(total_minutes: int) -> time_type:
    """Переводит минуты от полуночи обратно в time."""
    hours, minutes = divmod(total_minutes, 60)
    return time_type(hour=hours, minute=minutes)


def ranges_overlap(start_a: int, end_a: int, start_b: int, end_b: int) -> bool:
    """Проверяет, пересекаются ли два полуоткрытых интервала [start, end)."""
    return start_a < end_b and start_b < end_a


def format_date_for_button(value: date_type) -> str:
    """Форматирует дату для кнопки, например: '22 ноя, Вс'."""
    weekday = _WEEKDAYS_RU[value.weekday()]
    month = _MONTHS_RU[value.month - 1]
    return f"{value.day} {month}, {weekday}"


def format_date_for_message(value: date_type) -> str:
    """Форматирует дату для текста сообщения, например: '22.11.2026'."""
    return value.strftime("%d.%m.%Y")


def format_time_for_message(value: time_type) -> str:
    """Форматирует время для текста сообщения, например: '14:30'."""
    return value.strftime("%H:%M")