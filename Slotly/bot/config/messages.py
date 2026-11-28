"""Обёртка над словарём messages.yml с удобным доступом к текстам."""
from typing import Any, Dict


class Messages:
    """Доступ к текстам бота по "точечному" пути, например:

        messages.get("booking.confirm_button")
        messages.get("booking.success", master_name="Иван", date="01.12", time="14:00")
    """

    def __init__(self, data: Dict[str, Any]) -> None:
        self._data = data

    def get(self, path: str, **kwargs: Any) -> str:
        """Возвращает текст по пути вида 'section.key' с подстановкой переменных.

        При отсутствии ключа бросает понятную ошибку — чтобы сразу было видно,
        какой текст забыли добавить в messages.yml.
        """
        node: Any = self._data
        for part in path.split("."):
            if not isinstance(node, dict) or part not in node:
                raise KeyError(f"Текст '{path}' не найден в messages.yml")
            node = node[part]

        if not isinstance(node, str):
            raise TypeError(f"Текст '{path}' должен быть строкой")

        return node.format(**kwargs) if kwargs else node