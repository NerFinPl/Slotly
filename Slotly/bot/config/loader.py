"""Загрузка и кэширование конфигурационных файлов бота."""
from functools import lru_cache
from pathlib import Path

import yaml

from .messages import Messages
from .models import Settings

# Директория с конфигами — та же, где лежит этот файл.
_CONFIG_DIR = Path(__file__).resolve().parent
_SETTINGS_PATH = _CONFIG_DIR / "settings.yml"
_MESSAGES_PATH = _CONFIG_DIR / "messages.yml"


def _read_yaml(path: Path) -> dict:
    """Читает YAML-файл и возвращает его содержимое как словарь."""
    if not path.exists():
        raise FileNotFoundError(f"Файл конфигурации не найден: {path}")

    with path.open("r", encoding="utf-8") as file:
        return yaml.safe_load(file) or {}


@lru_cache(maxsize=1)
def load_settings() -> Settings:
    """Загружает и валидирует settings.yml. Результат кэшируется."""
    raw_data = _read_yaml(_SETTINGS_PATH)
    return Settings(**raw_data)


@lru_cache(maxsize=1)
def load_messages() -> Messages:
    """Загружает messages.yml. Результат кэшируется."""
    raw_data = _read_yaml(_MESSAGES_PATH)
    return Messages(raw_data)


def reload_config() -> None:
    """Сбрасывает кэш конфигов — пригодится, если захотим добавить
    команду /reload_config для админа без перезапуска бота.
    """
    load_settings.cache_clear()
    load_messages.cache_clear()