"""
Main Entry Point
Jalankan Telegram Bot + Scheduler bersamaan
"""
import asyncio
import os
from dotenv import load_dotenv
from loguru import logger

load_dotenv()

from database.crud import init_db
from bot.handlers import build_application
from scheduler.worker import scheduler_loop


async def main():
    logger.info("🚀 Memulai IG Auto Scheduler...")

    # Init database
    await init_db()
    logger.info("✅ Database siap")

    # Build telegram bot
    app = build_application()

    # Jalankan scheduler di background
    scheduler_task = asyncio.create_task(scheduler_loop())
    logger.info("✅ Scheduler berjalan di background")

    # Jalankan bot
    logger.info("✅ Bot Telegram aktif...")
    async with app:
        await app.initialize()
        await app.start()
        await app.updater.start_polling(drop_pending_updates=True)

        # Tunggu sampai dihentikan
        try:
            await asyncio.Event().wait()
        except (KeyboardInterrupt, SystemExit):
            logger.info("Menghentikan bot...")

        await app.updater.stop()
        await app.stop()
        await app.shutdown()

    scheduler_task.cancel()
    logger.info("👋 Bot berhenti.")


if __name__ == "__main__":
    asyncio.run(main())
