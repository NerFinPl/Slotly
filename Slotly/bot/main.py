"""Точка входа бота: инициализация БД, сборка диспетчера, запуск polling."""
import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiohttp import web
from dotenv import load_dotenv

from .database.engine import init_db
from .handlers import booking, my_bookings, start, support
from .webhook.server import create_webhook_app


logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
logger = logging.getLogger(__name__)

async def main() -> None:
    load_dotenv()
    bot_token = os.environ["BOT_TOKEN"]

    await init_db()
    logger.info("База данных готова")

    bot = Bot(token=bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher.include_router(start.router)
    dispatcher.include_router(booking.router)
    dispatcher.include_router(my_bookings.router)
    dispatcher.include_router(support.router)

    # Вебхук-сервер оплаты запускается в том же процессе, на отдельном порту.
    runner = web.AppRunner(create_webhook_app(bot))
    await runner.setup()
    site = web.TCPSite(runner, os.getenv("WEBHOOK_HOST", "0.0.0.0"), int(os.getenv("WEBHOOK_PORT", "8080")))
    await site.start()
    logger.info("Вебхук-сервер оплаты запущен на порту %s", os.getenv("WEBHOOK_PORT", "8080"))

    await bot.delete_webhook(drop_pending_updates=True)
    try:
        logger.info("Бот запускается...")
        await dispatcher.start_polling(bot)
    finally:
        await runner.cleanup()

if __name__ == "__main__":
    asyncio.run(main())