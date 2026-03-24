"""
Scheduler Worker
Loop tiap menit, cek queue yang sudah waktunya, lalu upload
"""
import asyncio
import os
import random
from datetime import datetime
from loguru import logger

from database.crud import get_due_items, update_queue_status, get_ig_account, update_ig_session
from core.ig_uploader import upload_reel, get_random_delay


SCHEDULER_INTERVAL = 15  # cek tiap 15 detik
MAX_RETRY = 3
_running = False


async def process_queue_item(item) -> None:
    """Proses 1 item dari queue"""
    logger.info(f"Proses queue #{item.id} -> account_id:{item.ig_account_id}")

    # Set status jadi uploading
    await update_queue_status(item.id, "uploading")

    # Ambil data akun IG
    account = await get_ig_account(item.ig_account_id)
    if not account or not account.is_active:
        await update_queue_status(item.id, "failed", error="Akun IG tidak ditemukan atau nonaktif")
        return

    if not account.session_data:
        await update_queue_status(item.id, "failed", error="Session IG belum ada, perlu login ulang")
        return

    # Delay hanya kalau bukan "sekarang" (scheduled lebih dari 30 detik dari sekarang)
    from datetime import datetime
    time_diff = (item.scheduled_at - datetime.now()).total_seconds()
    if time_diff > 30:
        delay = get_random_delay()
        logger.info(f"Delay {delay}s sebelum upload...")
        await asyncio.sleep(delay)
    else:
        logger.info("Upload sekarang (tanpa delay)")

    # Upload
    success, media_id_or_session, error = await upload_reel(
        session_data=account.session_data,
        video_path=item.video_path,
        caption=item.full_caption,
        proxy=account.proxy,
    )

    if success:
        # media_id_or_session di sini = (media_id, new_session) dari upload_reel
        # tapi kita modif sedikit return value-nya
        await update_queue_status(item.id, "done", media_id=media_id_or_session)
        logger.success(f"Queue #{item.id} selesai upload!")
    else:
        retry = item.retry_count + 1
        if retry >= MAX_RETRY:
            await update_queue_status(item.id, "failed", error=f"[Retry {retry}] {error}")
            logger.error(f"Queue #{item.id} GAGAL permanen: {error}")
        else:
            # Reschedule dengan increment retry
            from database.crud import AsyncSessionLocal
            from database.models import QueueItem
            from sqlalchemy import update
            async with AsyncSessionLocal() as session:
                await session.execute(
                    update(QueueItem)
                    .where(QueueItem.id == item.id)
                    .values(status="pending", retry_count=retry, error_message=error)
                )
                await session.commit()
            logger.warning(f"Queue #{item.id} akan dicoba ulang (retry {retry}/{MAX_RETRY})")


async def scheduler_loop():
    """Loop utama scheduler"""
    global _running
    _running = True
    logger.info("🕐 Scheduler mulai berjalan...")

    while _running:
        try:
            due_items = await get_due_items()

            if due_items:
                logger.info(f"📤 Ada {len(due_items)} item siap upload")
                for item in due_items:
                    if not _running:
                        break
                    await process_queue_item(item)
            else:
                from database.crud import AsyncSessionLocal
                from database.models import QueueItem as QI
                from sqlalchemy import select as sel_
                async with AsyncSessionLocal() as s:
                    r = await s.execute(sel_(QI).where(QI.status == "pending"))
                    pending_all = r.scalars().all()
                if pending_all:
                    from datetime import datetime
                    now = datetime.now()
                    for p in pending_all:
                        diff = (p.scheduled_at - now).total_seconds() / 60
                        logger.debug(f"Queue #{p.id} pending, upload dalam {diff:.1f} menit")
                else:
                    logger.debug("Tidak ada item yang perlu diupload sekarang")

        except Exception as e:
            logger.error(f"Error di scheduler loop: {e}")

        # Tunggu sebelum cek lagi
        await asyncio.sleep(SCHEDULER_INTERVAL)

    logger.info("Scheduler berhenti.")


def stop_scheduler():
    global _running
    _running = False