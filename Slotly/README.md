# Telegram-бот бронирования для барбершопа

## Установка

1. Создать виртуальное окружение и установить зависимости:

   python -m venv venv
   source venv/bin/activate   # Windows: venv\Scripts\activate
   pip install -r requirements.txt

2. Скопировать `.env.example` в `.env` и заполнить `BOT_TOKEN`.

3. Настроить `bot/config/settings.yml` (мастера, услуги, часы работы, контакт поддержки)
   и `bot/config/messages.yml` (все тексты бота).

## Запуск

   python -m bot.main

При первом запуске автоматически создаётся файл БД SQLite и нужные таблицы.

## Структура проекта

- `bot/config` — конфигурация (settings.yml, messages.yml) и их загрузка/валидация.
- `bot/database` — модели SQLAlchemy, подключение к БД, репозитории.
- `bot/services` — бизнес-логика (генерация доступных слотов времени).
- `bot/states` — FSM-состояния диалогов.
- `bot/keyboards` — клавиатуры и callback_data.
- `bot/handlers` — обработчики сообщений и callback-кнопок.