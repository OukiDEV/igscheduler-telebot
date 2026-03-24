"""
Database connection & helper functions
"""
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional
import os

from .models import Base, User, IGAccount, QueueItem, UserPlan

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./igscheduler.db")

engine = create_async_engine(DATABASE_URL, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def init_db():
    """Buat semua tabel kalau belum ada"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


@asynccontextmanager
async def get_session():
    """Context manager untuk database session"""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# ─── USER ────────────────────────────────────────────────────────────────────

async def get_or_create_user(telegram_id: int, username: str = None, full_name: str = None) -> User:
    async with get_session() as session:
        result = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = result.scalar_one_or_none()
        if not user:
            user = User(
                telegram_id=telegram_id,
                username=username,
                full_name=full_name,
            )
            session.add(user)
            await session.flush()
            await session.refresh(user)
        return user


async def get_user(telegram_id: int) -> Optional[User]:
    async with get_session() as session:
        result = await session.execute(select(User).where(User.telegram_id == telegram_id))
        return result.scalar_one_or_none()


async def set_user_plan(telegram_id: int, plan: str, expires_at: datetime = None):
    async with get_session() as session:
        await session.execute(
            update(User)
            .where(User.telegram_id == telegram_id)
            .values(plan=plan, plan_expires_at=expires_at)
        )


# ─── IG ACCOUNTS ─────────────────────────────────────────────────────────────

async def add_ig_account(user_id: int, username: str, session_data: str = None, proxy: str = None) -> IGAccount:
    async with get_session() as session:
        account = IGAccount(
            user_id=user_id,
            username=username,
            session_data=session_data,
            proxy=proxy,
        )
        session.add(account)
        await session.flush()
        await session.refresh(account)
        return account


async def get_ig_accounts(user_id: int) -> list[IGAccount]:
    async with get_session() as session:
        result = await session.execute(
            select(IGAccount).where(IGAccount.user_id == user_id, IGAccount.is_active == True)
        )
        return result.scalars().all()


async def get_ig_account(account_id: int) -> Optional[IGAccount]:
    async with get_session() as session:
        result = await session.execute(select(IGAccount).where(IGAccount.id == account_id))
        return result.scalar_one_or_none()


async def update_ig_session(account_id: int, session_data: str):
    async with get_session() as session:
        await session.execute(
            update(IGAccount)
            .where(IGAccount.id == account_id)
            .values(session_data=session_data)
        )


async def delete_ig_account(account_id: int, user_id: int):
    async with get_session() as session:
        await session.execute(
            update(IGAccount)
            .where(IGAccount.id == account_id, IGAccount.user_id == user_id)
            .values(is_active=False)
        )


# ─── QUEUE ───────────────────────────────────────────────────────────────────

async def add_to_queue(
    user_id: int,
    ig_account_id: int,
    video_path: str,
    caption: str,
    hashtags: str,
    scheduled_at: datetime,
) -> QueueItem:
    async with get_session() as session:
        item = QueueItem(
            user_id=user_id,
            ig_account_id=ig_account_id,
            video_path=video_path,
            caption=caption,
            hashtags=hashtags,
            scheduled_at=scheduled_at,
        )
        session.add(item)
        await session.flush()
        await session.refresh(item)
        return item


async def get_pending_queue(ig_account_id: int) -> list[QueueItem]:
    async with get_session() as session:
        result = await session.execute(
            select(QueueItem)
            .where(
                QueueItem.ig_account_id == ig_account_id,
                QueueItem.status == "pending",
            )
            .order_by(QueueItem.scheduled_at)
        )
        return result.scalars().all()


async def get_due_items() -> list[QueueItem]:
    """Ambil semua item yang sudah waktunya upload"""
    async with get_session() as session:
        result = await session.execute(
            select(QueueItem)
            .options(selectinload(QueueItem.ig_account))
            .where(
                QueueItem.status == "pending",
                QueueItem.scheduled_at <= datetime.now(),
            )
            .order_by(QueueItem.scheduled_at)
        )
        return result.scalars().all()


async def update_queue_status(item_id: int, status: str, error: str = None, media_id: str = None):
    async with get_session() as session:
        values = {"status": status}
        if error:
            values["error_message"] = error
        if media_id:
            values["ig_media_id"] = media_id
            values["uploaded_at"] = datetime.utcnow()
        await session.execute(
            update(QueueItem).where(QueueItem.id == item_id).values(**values)
        )


async def get_user_queue(user_id: int, limit: int = 10) -> list[QueueItem]:
    async with get_session() as session:
        result = await session.execute(
            select(QueueItem)
            .where(QueueItem.user_id == user_id)
            .order_by(QueueItem.scheduled_at.desc())
            .limit(limit)
        )
        return result.scalars().all()


async def cancel_queue_item(item_id: int, user_id: int) -> bool:
    async with get_session() as session:
        result = await session.execute(
            update(QueueItem)
            .where(
                QueueItem.id == item_id,
                QueueItem.user_id == user_id,
                QueueItem.status == "pending",
            )
            .values(status="cancelled")
        )
        return result.rowcount > 0