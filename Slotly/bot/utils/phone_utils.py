"""Валидация и нормализация номера телефона клиента."""
import re

_PHONE_RE = re.compile(r"^\+?\d{9,15}$")


def normalize_phone(raw_text: str) -> str | None:
    """Приводит введённый текст к формату '+375291234567' либо возвращает None при невалидном вводе."""
    cleaned = re.sub(r"[\s\-\(\)]", "", raw_text)
    if not _PHONE_RE.match(cleaned):
        return None
    return cleaned if cleaned.startswith("+") else f"+{cleaned}"